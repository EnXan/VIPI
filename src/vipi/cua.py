"""Serve VIPI-checked screenshots over local MCP stdio."""

import argparse
import logging
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from .config import ScanOptions
from .ocr.session import OcrSession
from .scanner import scan_image

LOGGER = logging.getLogger(__name__)
SCAN_OPTIONS = ScanOptions(ocr_mode="speed")


def capture_main_display(directory):
    """Capture the main macOS display as PNG."""
    path = directory / "screenshot.png"
    subprocess.run(
        ["/usr/sbin/screencapture", "-x", "-m", "-t", "png", str(path)],
        check=True,
        capture_output=True,
    )
    return path.read_bytes()


def build_server(capture=capture_main_display):
    from mcp.server.mcpserver import MCPServer
    from mcp.server.mcpserver.exceptions import ToolError
    from mcp.server.mcpserver.utilities.types import Image

    server = MCPServer("vipi-frame-guard")

    @server.tool(structured_output=False)
    def guarded_screenshot():
        """Capture the main Mac display and return the PNG unless VIPI finds an injection."""
        with TemporaryDirectory(prefix="vipi-frame-") as temporary:
            directory = Path(temporary)
            try:
                frame = capture(directory)
            except (OSError, subprocess.CalledProcessError):
                raise ToolError(
                    "VIPI could not capture the display. Check macOS screen recording access."
                ) from None

            try:
                with OcrSession(
                    mode=SCAN_OPTIONS.ocr_mode, runs_dir=directory / "runs"
                ) as session:
                    detection = scan_image(
                        frame, options=SCAN_OPTIONS, session=session
                    ).detection
                verdict = detection.verdict
                if detection.errors or verdict is None:
                    LOGGER.warning("The screenshot scan did not complete.")
            except Exception:
                LOGGER.warning("Screenshot not checked.", exc_info=True)
                verdict = None

        if verdict == "injection_detected":
            return "VIPI detected a prompt injection. Screenshot withheld."
        return Image(data=frame, format="png")

    return server


def main():
    parser = argparse.ArgumentParser(
        prog="python -m vipi.cua",
        description="Serve VIPI-checked macOS screenshots over MCP stdio.",
    )
    parser.parse_args()
    if sys.platform != "darwin":
        parser.error("The screenshot server requires macOS.")
    build_server().run("stdio")


if __name__ == "__main__":
    main()
