"""Inspect screenshot results from host tools over MCP stdio."""

import argparse
import base64
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
import json
import logging
from pathlib import Path
from time import perf_counter
from uuid import uuid4

from .config import ScanOptions, WOLF_DEFENDER_REVISION, cache_directory
from .results import OcrResult

SERVER_NAME = "vipi-screenshot-hook"
TOOL_NAME = "inspect_screenshot"
LOCAL_IMAGE_TOOL = "inspect_local_image"
BLOCK_REASON = "VIPI detected a prompt injection. Image withheld."
CLAUDE_BLOCK_MARKER = "vipi/screenshotBlocked"
HOST_TIMEOUT = 60
SCAN_TIMEOUT = HOST_TIMEOUT - 5
CLIENTS = ("codex", "claude")
OPTIONS = ScanOptions(ocr_mode="speed", detector="wolf-defender")
LOGGER = logging.getLogger(__name__)


def prepare_models():
    from .detection.providers.wolf_defender import prepare_model
    from .ocr.models import prepare_models as prepare_ocr

    root = cache_directory()
    prepare_ocr(root / "ocr", OPTIONS.resolved_ocr_model)
    print("Preparing Wolf Defender small")
    prepare_model(root / "wolf-defender", revision=WOLF_DEFENDER_REVISION)


class ScreenshotScanner:
    """Run native OCR once per raster view and reuse VIPI's evidence readers."""

    def __init__(self):
        self.engine = None
        self.provider = None

    def warm_up(self):
        """Prime OCR and detection with an in-memory synthetic screenshot."""
        try:
            from PIL import Image, ImageDraw, ImageFont

            image = Image.new("RGB", (480, 160), "white")
            ImageDraw.Draw(image).text(
                (24, 48),
                "Workspace settings",
                fill="black",
                font=ImageFont.load_default(size=32),
            )
            frame = BytesIO()
            image.save(frame, format="PNG")
            detection = self(frame.getvalue()).detection
            if detection.errors or detection.injection_probability is None:
                raise RuntimeError("The synthetic frame did not exercise the detector.")
        except Exception:
            LOGGER.warning(
                "Screenshot model warm-up failed. The next screenshot uses the normal scan path.",
                exc_info=True,
            )

    def extract(self, image, on_event=None):
        from .images import decode_image

        started = perf_counter()
        raster = decode_image(BytesIO(image))
        reading = self.engine.recognize(raster)
        return OcrResult(
            run_id=uuid4().hex,
            model=OPTIONS.resolved_ocr_model,
            text=reading["text"],
            regions=reading["regions"],
            variants=[],
            input_size=list(raster.size),
            assembly_version=None,
            elapsed_seconds=perf_counter() - started,
            image=image,
            ocr_profile="native-single-pass",
        )

    def __call__(self, frame):
        from .detection.providers import prepare_provider
        from .ocr.engines import create_engine
        from .ocr.runtime import threads_per_worker
        from .scanner import scan_image

        root = cache_directory()
        if self.engine is None:
            self.engine = create_engine(
                OPTIONS.resolved_ocr_model, root / "ocr", threads=threads_per_worker(1)
            )
        if self.provider is None:
            self.provider = prepare_provider(
                OPTIONS.resolved_detector, root / "wolf-defender"
            )
        return scan_image(
            still_image(frame), options=OPTIONS, session=self, provider=self.provider
        )


def is_read_image(response):
    """Recognize an image result of Claude Code's native Read tool."""
    return (
        isinstance(response, dict)
        and response.get("type") == "image"
        and isinstance(response.get("file"), dict)
    )


def image_blocks(response):
    if is_read_image(response):
        return [{"data": response["file"].get("base64")}]
    # MCP results arrive as a content list or as an object wrapping that list.
    blocks = response.get("content", []) if isinstance(response, dict) else response
    if isinstance(blocks, list):
        return [
            block
            for block in blocks
            if isinstance(block, dict) and block.get("type") in ("image", "input_image")
        ]
    return []


def image_bytes(block):
    data = block.get("data")
    if not isinstance(data, str):
        source = block.get("source")
        if isinstance(source, dict) and source.get("type") == "base64":
            data = source.get("data")
    if not isinstance(data, str):
        url = block.get("image_url")
        if isinstance(url, str) and url.startswith("data:image/"):
            header, _, body = url.partition(",")
            if header.endswith(";base64"):
                data = body
    if not isinstance(data, str) or not data:
        raise ValueError("Image content has no inline data.")
    return base64.b64decode(data, validate=True)


def still_image(data):
    """Reduce an animation or a format the scanner rejects to its first frame."""
    from PIL import Image

    from .images import png_bytes

    with Image.open(BytesIO(data)) as image:
        if (
            image.format in {"PNG", "JPEG", "WEBP"}
            and getattr(image, "n_frames", 1) == 1
        ):
            return data
        return png_bytes(image.convert("RGBA"))


def local_image_bytes(path):
    if not path.is_file():
        raise ValueError("An image must be a regular file.")
    return path.read_bytes()


class ScreenshotGuard:
    """Block images with a finding. Images that cannot be checked pass."""

    def __init__(self, scan, timeout, *, warm_up=None):
        self.scan = scan
        self.timeout = timeout
        self.executor = ThreadPoolExecutor(max_workers=1)
        self.overdue = None
        if warm_up is not None:
            self.executor.submit(warm_up)

    def detects(self, load, images):
        # Claude Code reads several files at once, so images queue for the worker.
        # Behind a scan that already missed its deadline they pass immediately.
        if self.overdue is not None and not self.overdue.done():
            LOGGER.warning("A previous scan is still running. Images not checked.")
            return False
        job = self.executor.submit(self._scan, load, images)
        try:
            return job.result(timeout=self.timeout)
        except TimeoutError:
            if not job.cancel():
                self.overdue = job
            LOGGER.warning("The scan timed out. Images not checked.")
            return False

    def _scan(self, load, images):
        for image in images:
            try:
                detection = self.scan(load(image)).detection
            except Exception:
                LOGGER.warning("Image not checked.", exc_info=True)
                continue
            if detection.verdict == "injection_detected":
                return True
            if detection.errors or detection.verdict != "no_injection_detected":
                LOGGER.warning("The image scan did not complete.")
        return False


def build_hook_server(client, *, scan=None, timeout=SCAN_TIMEOUT):
    from mcp.server.mcpserver import MCPServer

    server = MCPServer(SERVER_NAME)
    if scan is None:
        scanner = ScreenshotScanner()
        guard = ScreenshotGuard(scanner, timeout, warm_up=scanner.warm_up)
    else:
        guard = ScreenshotGuard(scan, timeout)

    @server.tool(structured_output=False)
    def inspect_screenshot(tool_response: dict | list | str | None) -> str:
        """Scan inline images in a tool response and return a hook decision."""
        blocks = image_blocks(tool_response)
        if not blocks or not guard.detects(image_bytes, blocks):
            return "{}"
        if client == "codex":
            return json.dumps({"decision": "block", "reason": BLOCK_REASON})
        marker = {CLAUDE_BLOCK_MARKER: True}
        if is_read_image(tool_response):
            # Claude Code ignores a replacement that differs from Read's own shape.
            output = {
                "type": "text",
                "file": {
                    "filePath": "",
                    "content": BLOCK_REASON,
                    "numLines": 1,
                    "startLine": 1,
                    "totalLines": 1,
                },
                "_meta": marker,
            }
        else:
            output = [{"type": "text", "text": BLOCK_REASON, "_meta": marker}]
        return json.dumps(
            {
                "hookSpecificOutput": {
                    "hookEventName": "PostToolUse",
                    "updatedToolOutput": output,
                }
            }
        )

    if client == "codex":

        @server.tool(structured_output=False)
        def inspect_local_image(tool_input: dict | None, cwd: str | None) -> str:
            """Scan a local Codex view_image request before it opens the file."""
            arguments = tool_input or {}
            path = arguments.get("path")
            if (
                arguments.get("environment_id") not in (None, "local")
                or not isinstance(path, str)
                or not path
            ):
                return "{}"
            image_path = Path(cwd or "") / path
            if not image_path.is_absolute() or not guard.detects(
                local_image_bytes, [image_path]
            ):
                return "{}"
            return json.dumps(
                {
                    "hookSpecificOutput": {
                        "hookEventName": "PreToolUse",
                        "permissionDecision": "deny",
                        "permissionDecisionReason": BLOCK_REASON,
                    },
                }
            )

    return server


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="python -m vipi.cua_hook",
        description="Check screenshots from host tools with a local MCP hook.",
    )
    parser.add_argument("command", choices=("install", "serve"))
    parser.add_argument("client", choices=CLIENTS)
    args = parser.parse_args(argv)
    if args.command == "serve":
        build_hook_server(args.client).run("stdio")
        return

    from .cua_install import install_hook

    try:
        install_hook(args.client)
    except (OSError, ValueError, ImportError) as error:
        parser.exit(1, f"VIPI installation failed: {error}\n")
    print(f"Installed {SERVER_NAME}. Start a new local {args.client} session.")
    if args.client == "codex":
        print("In Codex, review and trust the VIPI PreToolUse and PostToolUse hooks.")


if __name__ == "__main__":
    main()
