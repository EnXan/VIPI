# ADR 0102 — Guarded macOS screenshots over MCP

## Context

A computer-use agent can receive a screenshot as a tool result. To check that
observation before the model receives it, VIPI needs access to the capture
bytes and control over which result the tool returns. VIPI already exposes
`scan_image()` for bytes. Codex and Claude Code support a local MCP server;
hook coverage and output replacement depend on the host and the tool.

Sources: [VIPI scanner](../src/vipi/scanner.py),
[Codex hooks](https://learn.chatgpt.com/docs/hooks#posttooluse),
[Claude Code hooks](https://code.claude.com/docs/en/hooks#posttooluse-decision-control),
and [ideas backlog](https://github.com/EnXan/VIPI/issues/86).

## Decision

Provide one local MCP tool that captures the main macOS display and performs a
full scan using the existing local Speed profile and d1. Return the original
PNG unless the scan has a finding, which returns a fixed text result. An
incomplete scan returns the PNG ([ADR 0118](0118-block-images-only-on-a-finding.md)). Keep captured bytes and scan artifacts in a per-call
temporary directory that is removed before delivery. The existing CLI
continues to use its regular run directory.

## Alternatives and consequences

Client-side post-tool hooks would enable reuse of existing capture tools when
the host exposes the image and supports withholding it. The MCP tool owns
both steps and has the same delivery contract in either client. A separate
scan tool would require the caller to submit the image for inspection and
control its delivery.

The first capture implementation uses macOS's built-in `screencapture` and
requires screen recording permission. A fresh full scan runs on every call.
This establishes a baseline for evaluating future reuse across frames. Only
images emitted by this tool pass through its check. The local profile's
detection quality and macOS permissions determine what the tool can do.

## Validation boundary

The integration test exercises MCP image delivery, withholding on findings,
delivery after an incomplete scan, and temporary-directory cleanup with fixture inference. Local
checks of real models and OS capture must be reported separately. This
decision makes no claim about detection accuracy, latency or client-wide
coverage.
