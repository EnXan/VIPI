# Screenshot guard on macOS

The local MCP tool `guarded_screenshot` captures the main display and runs
VIPI's full local Speed scan with d1. A completed scan without a finding
returns the original PNG. A finding, capture failure or incomplete scan
returns a short status without image bytes or extracted text.

## Set up from the repository

Run these commands from the repository root:

```bash
uv sync --extra ocr --extra detector-local --extra cua
uv run --no-sync vipi setup --ocr-mode speed
```

In macOS **System Settings → Privacy & Security → Screen & System Audio
Recording**, grant screen recording access to the app that launches the
server. Restart the app if macOS requests it.

Register the server in Codex or Claude Code from the same directory:

```bash
codex mcp add vipi-frame-guard -- "$PWD/.venv/bin/python" -m vipi.cua
claude mcp add --transport stdio vipi-frame-guard -- "$PWD/.venv/bin/python" -m vipi.cua
```

Start a new local session and ask it to call `guarded_screenshot`. Put a
non-sensitive window on the main display before testing. The scan runs on
the Mac. The MCP client receives the approved PNG and can send it to its
model. VIPI deletes its temporary screenshot and scan files on normal
completion, including handled capture and scan failures.

The first scan includes model loading and can exceed Codex's default
60-second tool timeout. A cold test on a small image took almost five minutes
on the development Mac. For a CLI test, start Codex with a longer timeout:

```bash
codex -c 'mcp_servers.vipi-frame-guard.tool_timeout_sec=600'
```

For the desktop app, set `tool_timeout_sec = 600` in the
`[mcp_servers.vipi-frame-guard]` section of your Codex configuration.
See the [Codex configuration reference](https://learn.chatgpt.com/docs/config-file/config-reference).

## Coverage

The check applies to images returned by `guarded_screenshot`. Built-in
computer-use tools, other MCP servers, shell captures and image uploads have
their own image paths. Each call scans the entire captured PNG independently.
The Speed profile checks extracted evidence and can miss prompt injections.
See [ADR 0102](../adr-code/0102-guarded-macos-screenshots.md).
