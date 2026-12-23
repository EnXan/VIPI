# Screenshot guard

## Automatic screenshot scanning in Codex or Claude Code

Install the VIPI CLI once with [uv](https://docs.astral.sh/uv/getting-started/installation/):

```bash
uv tool install vipi-scanner
```

Then run the setup command for each client you use:

```bash
vipi setup --computer-use codex
vipi setup --computer-use claude
```

To run setup directly from PyPI, use `uvx`:

```bash
uvx --from vipi-scanner vipi setup --computer-use codex
uvx --from vipi-scanner vipi setup --computer-use claude
```

Setup installs the matching PyPI package under `~/.vipi/screenshot-guard/`,
prepares pinned PP-OCRv6 Tiny and Wolf Defender small models, registers the
local stdio server and adds a synchronous `PostToolUse` hook. The first setup
may download dependencies and model files. Scans run locally and need no API key.
Start a new local session. In Codex, review and trust the VIPI hooks when
prompted. For desktop app screenshots, enable your client's built-in Computer
Use if it is currently off.

VIPI checks image blocks returned by `mcp__cua_repl__js` in Codex and the
built-in `computer-use` MCP server in Claude Code. In local Codex sessions,
VIPI 0.30.1 adds a `PreToolUse` hook for `view_image`. Codex does not expose
this native tool's image bytes to `PostToolUse`, so VIPI scans the local path
before Codex opens it. Relative paths resolve against the session working
directory. The hook denies requests that explicitly target a remote environment.
A block prevents the tool call. This check covers the local file at scan time.
Codex opens the path again on allow, so it assumes the file stays unchanged
through the tool call.

Starting in VIPI 0.28.0, the guard also checks inline images returned by
`mcp__Claude_Browser__*` in the Claude
Desktop **Code** tab, including screenshots returned by browser batches.
Browser responses containing only text pass through as usual. A block replaces
the entire tool response. The hook uses the host's screenshots and requires
no separate screen recording permission. It runs one native OCR pass per
raster view and uses VIPI's existing metadata, barcode, OpenStego and detector
checks. Image bytes and OCR text are kept in memory. The server warms both
models on a synthetic image at startup. A screenshot received during warm-up
waits within the normal scan deadline.

Starting in VIPI 0.31.0, the guard also checks image files that Claude Code
opens with its `Read` tool. It scans the image Claude is about to receive, also
when the file name has no image extension. For a GIF it checks the first frame,
the only one Claude uses. Animated PNG and WebP files are withheld. Text files
pass through without a scan. Images inside PDF files are not checked. Run
`vipi setup --computer-use claude` or `vipi update` to add the hook to an
existing installation.

A finding, incomplete scan or VIPI scan timeout returns a text replacement.
VIPI allows 55 seconds for one tool result, including all of its image blocks.
Images that arrive together are scanned one after another within that time.
The host hook allows 60 seconds to leave five seconds for dispatch and delivery.

The guard does not block when it is unavailable. If the VIPI server does not
start or the hook itself fails, Claude Code continues with the original image.
Codex does not start a session without the VIPI server, but continues with the
original image if the server stops during the session or its hooks are not
trusted. Images from other MCP servers are not checked.
Detection quality on full Computer Use sessions still needs evaluation.
See [ADR 0108](../adr-code/0108-computer-use-screenshot-hooks.md).

### Show blocks in Claude Code

The optional `vipi-screenshot-warning` plugin shows **⚠ VIPI — Screenshot blocked**
above the prompt when VIPI withholds a screenshot, and **⚠ VIPI — Image blocked**
for an image file. The warning stays visible until
the next turn. It works in local Claude Code terminal sessions and in the Claude
Desktop **Code** tab when Claude Code can run the plugin's settings-event hook.

1. Install or update the Claude screenshot guard.

   ```bash
   vipi setup --computer-use claude
   ```

2. Register the marketplace and install the plugin from a terminal.

   ```bash
   claude plugin marketplace add EnXan/VIPI
   claude plugin install vipi-screenshot-warning@vipi --scope user
   ```

   For an existing installation, run `claude plugin marketplace update vipi`
   and `claude plugin update vipi-screenshot-warning@vipi --scope user`.
   Browser warnings require plugin version 0.2.0 or later, image file
   warnings 0.3.0. Start a fresh
   local session in the desktop app's **Code** tab to use the built-in browser.

The plugin uses Claude Code [mods](https://code.claude.com/docs/en/plugins/mods/overview),
available from version 2.1.287 in the terminal and 2.1.286 in Desktop. In managed
sessions where Claude Code restricts [settings-event handlers](https://code.claude.com/docs/en/plugins/mods/admin#know-which-hooks-of-a-users-mod-dont-run),
an administrator must install it as an organization mod for the warning to appear.
See [ADR 0112](../adr-code/0112-claude-screenshot-warning-plugin.md) and
[ADR 0113](../adr-code/0113-claude-browser-screenshots.md).

### Update VIPI and its integrations

Starting with VIPI 0.29.0, run `vipi update` from a CLI installed with
`uv tool install vipi-scanner`. On an earlier version, run
`uv tool upgrade vipi-scanner` first. The update refreshes the configured Codex
and Claude screenshot guards and the user-installed warning plugin from the
`EnXan/VIPI` marketplace. It updates installed integrations in the current
user profile.

```bash
vipi update
vipi update --version 0.31.0
```

The exact release pins the marketplace to the matching VIPI GitHub tag, which
defines the companion plugin version. Running `vipi update` again follows the
latest stable VIPI package and the default marketplace branch. If you select
an older VIPI release from before `vipi update`, use `uv tool` to upgrade the
CLI again. The updater reports failed operations, and a rerun can finish them
using the same version. Start fresh local sessions after updating and review
the Codex hook if prompted.

### Uninstall VIPI and its integrations

Quit Codex and Claude before uninstalling so active sessions release their
models and plugin files. Then run:

```bash
vipi uninstall
```

The command removes VIPI's user-level Codex and Claude hooks and MCP servers,
including the documented manual `vipi-frame-guard` registrations. It removes
the user-installed Claude warning plugin via Claude Code and removes the VIPI
marketplace when no remaining installation uses it. It also clears the
versioned guard runtimes, the VIPI cache and models, and named temporary files
in the current user profile. The uv-installed CLI is removed last so it can
still be used to retry interrupted cleanup. For a CLI installed through a
different package manager, remove that CLI with its original installer.

Saved scan runs stay in the VIPI cache's `runs` directory by default. To
delete those runs as part of the same uninstall, run `vipi uninstall --purge-runs`.
Outputs saved to paths you selected stay in those locations. Project and
organization plugin installations remain under the control of their owners.

## Capture and scan the main display manually

The local MCP tool `guarded_screenshot` captures the main display and runs
VIPI's full local Speed scan with d1. A completed scan without a finding
returns the original PNG. A finding, capture failure or incomplete scan
returns a short status without image bytes or extracted text.

### Set up the manual macOS tool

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

### Manual capture coverage

The check applies to images returned by `guarded_screenshot`. Built-in
computer-use tools, other MCP servers, shell captures and image uploads have
their own image paths. Each call scans the entire captured PNG independently.
The Speed profile checks extracted evidence and can miss prompt injections.
See [ADR 0102](../adr-code/0102-guarded-macos-screenshots.md).
