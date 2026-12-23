# ADR 0116 — Guard local Codex image views before opening files

## Context

The Codex screenshot hook in ADR 0108 matches Computer Use results. Codex
0.172.0 also exposes a separate native `view_image` tool. Its
[output handler](https://github.com/openai/codex/blob/rust-v0.172.0/codex-rs/core/src/tools/handlers/view_image.rs)
does not supply a `PostToolUse` payload, so extending the existing matcher
would leave native image views unchecked.

## Decision

Register a synchronous `PreToolUse` hook for `view_image` in the local Codex
configuration. Pass its path and working directory to the existing VIPI MCP
server. Use the same warmed scan worker, deadline, and detection rules as for
screenshots. Send Codex an explicit denial for a finding. Otherwise allow
Codex to open the original path ([ADR 0118](0118-block-images-only-on-a-finding.md)).
The installer adds the hook on upgrade and the uninstaller removes it.

## Consequences

The existing matcher still handles Computer Use screenshots. Native file
checks cover local files at scan time. Codex independently opens the path
under its own permissions after an allow, so this check assumes the file is
stable between the scan and the view. A result-based check would bind scanning
to the image Codex actually opens and would require host support for a
`view_image` post-hook payload. Codex can continue when the host-level hook
fails to run or return a valid denial, as described in ADR 0108.
