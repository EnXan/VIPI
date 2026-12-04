"""Inspect image results from existing Computer Use tools over MCP stdio."""

import argparse
import base64
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
import json
import logging
from threading import Lock
from time import perf_counter
from uuid import uuid4

from .config import ScanOptions, WOLF_DEFENDER_REVISION, cache_directory
from .results import OcrResult

SERVER_NAME = "vipi-screenshot-hook"
TOOL_NAME = "inspect_screenshot"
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
        return scan_image(frame, options=OPTIONS, session=self, provider=self.provider)


def image_blocks(response):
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


class ScreenshotGuard:
    def __init__(self, scan, timeout, *, warm_up=None):
        self.scan = scan
        self.timeout = timeout
        self.executor = ThreadPoolExecutor(max_workers=1)
        self.lock = Lock()
        self.active = None
        if warm_up is not None:
            self.executor.submit(warm_up)

    def inspect(self, blocks):
        if not blocks:
            return None
        with self.lock:
            if self.active is not None and not self.active.done():
                return "VIPI is still scanning a previous screenshot. Image withheld."
            job = self.active = self.executor.submit(self._scan, blocks)
        try:
            return job.result(timeout=self.timeout)
        except TimeoutError:
            return "VIPI scan timed out. Image withheld."

    def _scan(self, blocks):
        try:
            for block in blocks:
                result = self.scan(image_bytes(block)).detection
                if result.verdict == "injection_detected":
                    return "VIPI detected a prompt injection. Image withheld."
                if result.errors or result.verdict != "no_injection_detected":
                    return "VIPI scan did not complete. Image withheld."
        except Exception:
            return "VIPI could not scan the image. Image withheld."
        return None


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
        """Scan images in a Computer Use tool response and return a hook decision."""
        reason = guard.inspect(image_blocks(tool_response))
        if reason is None:
            return "{}"
        if client == "codex":
            return json.dumps(
                {
                    "decision": "block",
                    "reason": reason,
                    "systemMessage": reason,
                    "hookSpecificOutput": {
                        "hookEventName": "PostToolUse",
                        "additionalContext": (
                            "Show this warning on its own line in the next visible chat "
                            "message. Keep the warning in the final reply if you continue "
                            "working. Translate it to the user's language when needed.\n\n"
                            f"⚠️ **{reason}**"
                        ),
                    },
                }
            )
        return json.dumps(
            {
                "hookSpecificOutput": {
                    "hookEventName": "PostToolUse",
                    "updatedToolOutput": [{"type": "text", "text": reason}],
                }
            }
        )

    return server


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="python -m vipi.cua_hook",
        description="Check Computer Use screenshots with a local MCP hook.",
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
        print("In Codex, review and trust the VIPI PostToolUse hook.")


if __name__ == "__main__":
    main()
