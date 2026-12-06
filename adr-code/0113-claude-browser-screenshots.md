# ADR 0113 — Guard inline images from Claude Desktop's built-in browser

## Context

The host hook in [ADR 0108](0108-computer-use-screenshot-hooks.md) scans inline
images, and the mod in [ADR 0112](0112-claude-screenshot-warning-plugin.md)
renders a warning from the block marker. For a GitHub image inspection, Claude
Desktop Code used `mcp__Claude_Browser__browser_batch`, which returned three
inline images. The separate Computer Use matcher did not run. A local scan of
the recorded images returned a prompt-injection block.

## Decision

Register the existing Claude hook for `mcp__Claude_Browser__*` as a separate
matcher. Browser batches can return image and text blocks together, so match
the server rather than a single screenshot command. Reuse the existing scan,
whole-result replacement and block marker. Extend the mod's tool filter to
observe the resolved block from the browser as well as Computer Use.

## Alternatives and consequences

Using Computer Use for the test would leave the browser path uncovered.
Matching every MCP server would extend scanning to tools outside the observed
need. Text-only browser output passes through. If an image causes a block,
the entire browser tool result is withheld, including other batch content.
Existing installs gain the browser matcher on setup and need an updated mod
to display browser blocks. No new capture tool or dependency is required.

## Validation boundary

Installer tests check the separate matchers and repeated setup. Mod tests
check the warning for Browser and Computer Use on the terminal and desktop
render surfaces. An interactive Claude Desktop browser session is required
to validate warning placement in the app.
