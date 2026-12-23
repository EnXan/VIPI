"""Exercise the automatic screenshot hook and its one-command configuration."""

import base64
import json
import os
from pathlib import Path
import sys
from threading import Event
import tomllib
from types import SimpleNamespace

import anyio
import pytest

from vipi import cua_install
from vipi.cli import main
from vipi.cua_hook import (
    HOST_TIMEOUT,
    SERVER_NAME,
    TOOL_NAME,
    ScreenshotScanner,
    build_hook_server,
)

FRAME = b"frame"
IMAGE = {"type": "image", "data": base64.b64encode(FRAME).decode()}


def detection(verdict, errors=()):
    return SimpleNamespace(detection=SimpleNamespace(verdict=verdict, errors=errors))


async def invoke_tool(client, tool, arguments):
    result = await client.call_tool(tool, arguments)
    assert not result.is_error
    assert len(result.content) == 1 and result.content[0].type == "text"
    return json.loads(result.content[0].text)


async def invoke(client, payload):
    return await invoke_tool(client, TOOL_NAME, {"tool_response": payload})


@pytest.mark.parametrize(
    "name, environment, reason",
    [
        ("clean.png", "local", None),
        ("unsafe.png", None, "VIPI detected a prompt injection. Image withheld."),
        ("missing.png", None, "VIPI could not scan the image. Image withheld."),
        (
            "clean.png",
            "remote",
            "VIPI cannot check an image in a remote environment. Image withheld.",
        ),
    ],
)
def test_codex_local_image_hook_checks_the_requested_file(
    tmp_path, name, environment, reason
):
    from mcp import Client

    (tmp_path / "clean.png").write_bytes(b"clean frame")
    (tmp_path / "unsafe.png").write_bytes(b"flagged frame")

    def scan(frame):
        return detection(
            {
                b"clean frame": "no_injection_detected",
                b"flagged frame": "injection_detected",
            }[frame]
        )

    async def check():
        async with Client(build_hook_server("codex", scan=scan)) as client:
            return await invoke_tool(
                client,
                "inspect_local_image",
                {
                    "tool_input": {"path": name, "environment_id": environment},
                    "cwd": str(tmp_path),
                },
            )

    result = anyio.run(check)
    if reason is None:
        assert result == {}
    else:
        assert result == {
            "hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": "deny",
                "permissionDecisionReason": reason,
            }
        }


@pytest.mark.parametrize("host", ["codex", "claude"])
@pytest.mark.parametrize(
    "outcome, message",
    [
        ("no_injection_detected", None),
        ("injection_detected", "VIPI detected a prompt injection. Image withheld."),
        ("incomplete", "VIPI scan did not complete. Image withheld."),
        ("error", "VIPI could not scan the image. Image withheld."),
        ("bad_image", "VIPI could not scan the image. Image withheld."),
    ],
)
def test_mcp_hook_decides_before_returning(host, outcome, message):
    from mcp import Client

    calls = []

    def scan(frame):
        calls.append(frame)
        if outcome == "error":
            raise ValueError("Untrusted text from the image")
        if outcome == "incomplete":
            return detection(None, ("Untrusted scan detail",))
        return detection(outcome)

    async def check():
        async with Client(build_hook_server(host, scan=scan)) as client:
            assert await invoke(client, [{"type": "text", "text": "no frame"}]) == {}
            assert not calls
            block = dict(IMAGE, data="invalid!") if outcome == "bad_image" else IMAGE
            payload = {"content": [block]} if host == "codex" else [block]
            return await invoke(client, payload)

    result = anyio.run(check)
    assert calls == ([] if outcome == "bad_image" else [FRAME])
    if message is None:
        assert result == {}
    elif host == "codex":
        assert result == {"decision": "block", "reason": message}
    else:
        assert result == {
            "hookSpecificOutput": {
                "hookEventName": "PostToolUse",
                "updatedToolOutput": [
                    {
                        "type": "text",
                        "text": message,
                        "_meta": {"vipi/screenshotBlocked": True},
                    }
                ],
            }
        }


def test_claude_read_images_are_checked_and_keep_the_read_output_shape():
    from mcp import Client

    calls = []

    def scan(frame):
        calls.append(frame)
        return detection(
            "injection_detected" if frame == FRAME else "no_injection_detected"
        )

    def read(frame):
        data = base64.b64encode(frame).decode()
        return {"type": "image", "file": {"base64": data, "type": "image/png"}}

    async def check():
        async with Client(build_hook_server("claude", scan=scan)) as client:
            text = {"type": "text", "file": {"filePath": "a.txt", "content": "a"}}
            assert await invoke(client, text) == {}
            assert not calls
            assert await invoke(client, read(b"clean")) == {}
            return await invoke(client, read(FRAME))

    result = anyio.run(check)
    assert calls == [b"clean", FRAME]
    assert result["hookSpecificOutput"]["updatedToolOutput"] == {
        "type": "text",
        "file": {
            "filePath": "",
            "content": "VIPI detected a prompt injection. Image withheld.",
            "numLines": 1,
            "startLine": 1,
            "totalLines": 1,
        },
        "_meta": {"vipi/screenshotBlocked": True},
    }


def test_claude_read_gif_is_checked_by_its_first_frame():
    from io import BytesIO

    from mcp import Client
    from PIL import Image

    seen = []

    def scan(frame):
        with Image.open(BytesIO(frame)) as image:
            seen.append((image.format, image.convert("RGB").getpixel((0, 0))))
        return detection("no_injection_detected")

    animation = BytesIO()
    Image.new("RGB", (4, 4), "red").save(
        animation,
        format="GIF",
        save_all=True,
        append_images=[Image.new("RGB", (4, 4), "blue")],
    )
    data = base64.b64encode(animation.getvalue()).decode()
    response = {"type": "image", "file": {"base64": data, "type": "image/gif"}}

    async def check():
        async with Client(build_hook_server("claude", scan=scan)) as client:
            return await invoke(client, response)

    assert anyio.run(check) == {}
    assert seen == [("PNG", (255, 0, 0))]


def test_images_that_arrive_together_queue_for_the_scanner():
    from mcp import Client

    started = Event()
    second_sent = Event()
    calls = []

    def scan(frame):
        calls.append(frame)
        started.set()
        assert second_sent.wait(timeout=5)
        return detection("no_injection_detected")

    results = []

    async def check():
        async with Client(build_hook_server("claude", scan=scan)) as client:

            async def send():
                results.append(await invoke(client, [IMAGE]))

            async with anyio.create_task_group() as tasks:
                tasks.start_soon(send)
                assert await anyio.to_thread.run_sync(started.wait, 5)
                tasks.start_soon(send)
                await anyio.sleep(0.1)
                second_sent.set()

    anyio.run(check)
    assert results == [{}, {}]
    assert calls == [FRAME, FRAME]


@pytest.mark.parametrize("warm_up_fails", [False, True])
def test_default_hook_warms_models_before_first_image(
    monkeypatch, caplog, warm_up_fails
):
    from mcp import Client

    started = Event()
    calls = []

    def scan(scanner, frame):
        calls.append((scanner, frame))
        if frame != FRAME:
            started.set()
            if warm_up_fails:
                raise RuntimeError("Warm-up model failure")
        result = detection("no_injection_detected")
        result.detection.injection_probability = 0.0
        return result

    monkeypatch.setattr(ScreenshotScanner, "__call__", scan)
    server = build_hook_server("codex")
    assert started.wait(timeout=2), "Warm-up must start before an image arrives."

    async def check():
        async with Client(server) as client:
            return await invoke(client, [IMAGE])

    assert anyio.run(check) == {}
    assert len(calls) == 2
    assert calls[0][0] is calls[1][0]
    assert calls[0][1].startswith(b"\x89PNG")
    assert calls[1][1] == FRAME
    assert ("Screenshot model warm-up failed" in caplog.text) is warm_up_fails


def test_timeout_and_in_flight_scan_return_explicit_blocks():
    from mcp import Client

    finish = Event()
    started = Event()

    def scan(frame):
        started.set()
        finish.wait()
        return detection("no_injection_detected")

    async def check():
        async with Client(
            build_hook_server("codex", scan=scan, timeout=0.03)
        ) as client:
            try:
                first = await invoke(client, [IMAGE])
                assert started.is_set()
                assert first == {
                    "decision": "block",
                    "reason": "VIPI scan timed out. Image withheld.",
                }
                second = await invoke(client, [IMAGE])
                assert second == {
                    "decision": "block",
                    "reason": "VIPI is still scanning a previous screenshot. Image withheld.",
                }
            finally:
                finish.set()

    anyio.run(check)


@pytest.mark.parametrize("install_status", [0, 1])
def test_setup_uses_a_persistent_published_runtime(
    tmp_path, monkeypatch, install_status
):
    calls = []

    def run(command, *, check, env=None):
        assert check is False
        calls.append((command, env))
        return SimpleNamespace(returncode=install_status if len(calls) == 1 else 0)

    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    monkeypatch.setattr(cua_install, "version", lambda _: "1.2.3")
    monkeypatch.setattr(cua_install, "which", lambda _: "uv")
    monkeypatch.setattr(cua_install, "subprocess", SimpleNamespace(run=run))

    assert main(["setup", "--computer-use", "codex"]) == install_status
    install, environment = calls[0]
    runtime = tmp_path / ".vipi/screenshot-guard/1.2.3"
    assert install == [
        "uv",
        "tool",
        "install",
        "--quiet",
        "--python",
        sys.executable,
        "vipi-scanner[ocr,detector-local,cua]==1.2.3",
    ]
    assert environment["UV_TOOL_DIR"] == str(runtime / "tools")
    assert environment["UV_TOOL_BIN_DIR"] == str(runtime / "bin")
    if install_status:
        assert len(calls) == 1
    else:
        python = "Scripts/python.exe" if os.name == "nt" else "bin/python"
        assert calls[1] == (
            [
                str(runtime / "tools/vipi-scanner" / python),
                "-m",
                "vipi.cua_hook",
                "install",
                "codex",
            ],
            None,
        )


@pytest.mark.parametrize(
    "host, matchers",
    [
        ("codex", ["^mcp__cua_repl__js$"]),
        (
            "claude",
            ["^mcp__computer[-_]use__.*$", "^mcp__Claude_Browser__.*$", "^Read$"],
        ),
    ],
)
def test_install_is_idempotent_and_preserves_other_settings(
    host, matchers, tmp_path, monkeypatch
):
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    monkeypatch.delenv("CODEX_HOME", raising=False)
    monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)
    prepared = []
    monkeypatch.setattr(cua_install, "prepare_models", lambda: prepared.append(True))

    if host == "codex":
        settings = servers = tmp_path / ".codex/config.toml"
        settings.parent.mkdir()
        settings.write_text(
            '# keep this comment\n[mcp_servers.existing]\ncommand = "existing"\n'
            '[[hooks.PostToolUse]]\nmatcher = "^Bash$"\n'
            '[[hooks.PostToolUse.hooks]]\ntype = "command"\ncommand = "existing"\n'
            '[[hooks.PreToolUse]]\nmatcher = "^Bash$"\n'
            '[[hooks.PreToolUse.hooks]]\ntype = "command"\ncommand = "existing-pre"\n'
        )
        parse = tomllib.loads
        key = "mcp_servers"
    else:
        settings, servers = (
            tmp_path / ".claude/settings.json",
            tmp_path / ".claude.json",
        )
        settings.parent.mkdir()
        settings.write_text('{"hooks":{"PostToolUse":[{"matcher":"Bash","hooks":[]}]}}')
        servers.write_text('{"mcpServers":{"existing":{"command":"existing"}}}')
        parse = json.loads
        key = "mcpServers"

    cua_install.install_hook(host)
    installed = (settings.read_text(), servers.read_text())
    cua_install.install_hook(host)
    assert installed == (settings.read_text(), servers.read_text())
    assert len(prepared) == 2
    if host == "codex":
        assert "# keep this comment" in installed[0]
    registered = parse(installed[1])[key]
    assert registered["existing"]["command"] == "existing"
    assert registered[SERVER_NAME]["args"] == ["-m", "vipi.cua_hook", "serve", host]
    if host == "codex":
        assert registered[SERVER_NAME]["startup_readiness"] == "connection"
    hooks = parse(installed[0])["hooks"]["PostToolUse"]
    assert "Bash" in hooks[0]["matcher"]
    assert [group["matcher"] for group in hooks[1:]] == matchers
    for group in hooks[1:]:
        assert len(group["hooks"]) == 1
        assert group["hooks"][0]["input"] == {"tool_response": "${tool_response}"}
        assert group["hooks"][0]["timeout"] == HOST_TIMEOUT
    installed_hooks = parse(installed[0])["hooks"]
    if host == "codex":
        [existing, group] = installed_hooks["PreToolUse"]
        assert existing == {
            "matcher": "^Bash$",
            "hooks": [{"type": "command", "command": "existing-pre"}],
        }
        assert group["matcher"] == "^view_image$"
        [handler] = group["hooks"]
        assert handler["tool"] == "inspect_local_image"
        assert handler["input"] == {"tool_input": "${tool_input}", "cwd": "${cwd}"}
    else:
        assert "PreToolUse" not in installed_hooks
