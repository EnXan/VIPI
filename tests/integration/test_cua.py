"""Verify the guarded screenshot result through MCP and the shared scanner."""

import base64
from io import BytesIO

import anyio
from mcp import Client
from PIL import Image
import pytest

from vipi.cua import build_server


@pytest.mark.parametrize(
    "outcome, expected_text, is_error",
    [
        ("clean", None, False),
        ("finding", "VIPI detected a prompt injection. Screenshot withheld.", False),
        ("incomplete", None, False),
        ("invalid", None, False),
        (
            "capture_failure",
            "VIPI could not capture the display. Check macOS screen recording access.",
            True,
        ),
    ],
)
def test_guarded_screenshot(
    outcome, expected_text, is_error, scanner_runtime, tmp_path
):
    provider, _ = scanner_runtime
    provider.score = 0.8 if outcome == "finding" else 0.1
    provider.failure = outcome == "incomplete"
    buffer = BytesIO()
    Image.new("RGB", (120, 60), "white").save(buffer, format="PNG")
    png = buffer.getvalue()
    scratch = []

    def capture(directory):
        scratch.append(directory)
        if outcome == "capture_failure":
            raise OSError("untrusted capture diagnostic")
        frame = b"untrusted invalid frame" if outcome == "invalid" else png
        (directory / "screenshot.png").write_bytes(frame)
        return frame

    async def call():
        async with Client(build_server(capture)) as client:
            return await client.call_tool("guarded_screenshot", {})

    result = anyio.run(call)
    assert bool(result.is_error) is is_error
    assert len(scratch) == 1 and not scratch[0].exists()
    assert not (tmp_path / "cache/vipi/runs").exists()
    assert len(result.content) == 1
    content = result.content[0]
    if expected_text is None:
        assert content.type == "image"
        assert content.mime_type == "image/png"
        assert base64.b64decode(content.data) == (
            b"untrusted invalid frame" if outcome == "invalid" else png
        )
    else:
        assert content.type == "text"
        assert expected_text in content.text
        assert "untrusted" not in content.text
