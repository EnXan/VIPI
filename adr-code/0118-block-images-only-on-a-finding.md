# ADR 0118 — Block images only on a finding

Status: Accepted, 2026-12-23. Amends [ADR 0102](0102-guarded-macos-screenshots.md),
[ADR 0108](0108-computer-use-screenshot-hooks.md) and
[ADR 0116](0116-codex-local-image-guard.md).

## Context

The screenshot guards released an image only after a completed clean scan. They
withheld it on scan errors, unsupported formats, timeouts, a busy worker and
remote Codex paths, and Codex did not start without the VIPI server. With the
`Read` hook ([ADR 0117](0117-claude-read-image-guard.md)) this would withhold
harmless files during normal work. The maintainer decided that the guards must
allow by default.

## Decision

- The hooks and the manual `guarded_screenshot` tool block only on the verdict
  `injection_detected`. Every other outcome passes and logs a warning.
- One unreadable image does not stop the check of the other images in a result.
- The Codex server registration is no longer `required`. Setup removes the flag
  from existing installations.
- Animations and formats the scanner rejects are reduced to their first frame
  and scanned, so that allowing them does not leave them unchecked.
  [Claude uses only the first frame](https://platform.claude.com/docs/en/build-with-claude/vision)
  of an animation.

`vipi scan` and the GitHub Action keep exit code 2 for incomplete scans.

## Alternatives and consequences

Withholding unchecked images protects better against an image built to break or
outlast the scan. It also stops harmless work whenever VIPI fails. With this
decision such an image reaches the model, and the user sees no message in the
client. The guard reduces risk and does not guarantee that every image was
checked.

## Validation boundary

Tests cover findings, scan errors, invalid and missing images, timeouts, mixed
results and first frames of GIF, PNG and WebP. Claude Code 2.1.357 and Codex
0.180.0 on Linux were run with real models and stub model APIs. Desktop apps,
macOS and Windows were not tested.
