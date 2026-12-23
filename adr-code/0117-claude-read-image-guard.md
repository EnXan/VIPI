# ADR 0117 — Guard image files opened with Claude Code's Read tool

Status: Accepted, 2026-12-23. Amends [ADR 0108](0108-computer-use-screenshot-hooks.md).

## Context

The Claude hooks in ADR 0108 and [ADR 0113](0113-claude-browser-screenshots.md)
match Computer Use and the built-in browser. In a test with Claude Code 2.1.357
and a stub Messages API, `Read` delivered `examples/visible-injection.png` to
the model unchecked. Codex already checks its equivalent, `view_image`
([ADR 0116](0116-codex-local-image-guard.md)).

Observed in the same setup:

- `Read` recognizes images by content. A PNG without a file extension also
  reached the model as an image.
- `PostToolUse` receives the encoded image. Claude Code ignores a replacement
  that does not have the shape of `Read`'s own output.
- Claude Code runs several `Read` calls at once.

## Decision

Register the existing `inspect_screenshot` hook for `^Read$` on `PostToolUse`.
Return a block as a `Read` text result with the marker the warning plugin uses.
Results without an image pass through without a scan.

Queue images that arrive together within the 55-second deadline. ADR 0108
blocked a new image while the worker was busy, which would withhold harmless
files that Claude opens in parallel. The immediate block remains while a scan
that missed its deadline still runs.

Check a GIF by its first frame, because
[Claude uses only that frame](https://platform.claude.com/docs/en/build-with-claude/vision).

An unavailable guard does not block images. The maintainer decided this because
blocking would interrupt normal work whenever the guard fails.

## Alternatives and consequences

- **`PreToolUse` with the file path**, as for Codex: Claude Code opens the file
  again afterwards, and the hook would have to repeat its image detection.
- **A filter on file extensions** avoids calls for text files but misses images
  without an extension.

Every `Read` result now goes to the local VIPI server. A small text file took
26 ms in the test. At session start, `Read` waits until the server is connected.
Animated PNG and WebP files are withheld as for screenshots. PDF pages and
images from other MCP servers remain unchecked.

## Validation boundary

Tests cover the `Read` result shape, GIF frames, queued images and the plugin
warning. Claude Code 2.1.357 on Linux with real models and a stub Messages API
withheld attack images, including one without an extension and one among four
parallel reads, and passed harmless images and text. The Claude Desktop **Code**
tab was not tested.
