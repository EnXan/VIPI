# ADR 0108 — Guard host Computer Use screenshots with an MCP hook

## Context

Install VIPI once and check images from the host's usual Computer Use tool.
The manual server in ADR 0102 established the scan-and-withhold behavior.
A live desktop frame then took about 19 minutes with full OCR recovery and
d1. Local integration tests with Codex 0.162.1 and Claude Code 2.1.296 showed
that an explicit hook response can replace an image. Both clients forwarded
the image when the hook itself failed or timed out.

Sources: [Codex MCP hooks](https://learn.chatgpt.com/docs/hooks#mcp-tool-hooks),
[Claude Code MCP hooks](https://code.claude.com/docs/en/hooks#mcp-tool-hook-fields),
and [Wolf Defender](0087-wolf-defender-replaces-prompt-guard.md).

## Decision

Register one local stdio MCP server and one synchronous `PostToolUse` handler
for the selected host. The handler passes the existing tool result JSON.
The server processes inline image blocks and returns a host-specific
replacement for findings and scan failures. Its result contains no OCR text.
Codex requires a live VIPI connection at session startup and retains its
normal hook review process.

Run one native PP-OCRv6 Tiny pass per raster view with Wolf Defender and the
shared scanner's additional evidence readers. A single in-memory worker keeps
the OCR engine and detector warm. If the worker is still busy, a new image
gets a block response. The 55-second scan deadline leaves five seconds of the
60-second hook window for host dispatch and delivery. A timed-out inference
may finish in the worker, but its late result cannot release the screenshot.

When the MCP server starts, it queues one synthetic image on the scan worker
to warm both models. MCP can connect while the models load. A screenshot that
arrives during warm-up queues behind it within the existing scan deadline.
If warm-up fails, the server logs the failure and the normal scan path can
retry. The synthetic image stays in memory.

The installer prepares the models before writing host config. It registers the
Claude MCP server before the hook so an interrupted install can be retried.

When a Codex hook blocks a screenshot, VIPI sends the fixed reason in
`systemMessage` and uses `PostToolUse` developer context to ask for a
standalone warning in the chat. The hook details record the warning.
The assistant generates the chat line. Blocking is independent of that reply.

## Alternatives and consequences

The full local scan provides OCR review and recovery, which increases
coverage and exceeded the interactive hook window in the measured run.
Single-pass OCR omits that recovery. Its recall on desktop screenshots is
unmeasured. Hosted providers would require credentials and transmit evidence
outside the local machine. Separate capture would introduce a second source
of screenshots and a separate permission.

The scanner returns an explicit block for errors and deadline expiry within
its process. Host-level hook failure can still forward the original image.
The check covers the configured Computer Use tool results and their inline
images. The first model setup can download the pinned model files.

## Validation boundary

Integration tests cover MCP result decisions, timeout, warm-up ordering,
warm-up failure and installer idempotency. Local model checks use repository examples. Native Codex Desktop
hook review and authenticated Claude Code Computer Use still require a host
session. The example results do not establish screenshot recall or throughput.
