# ADR 0112 — Show Claude screenshot blocks above the prompt

## Context

The automatic screenshot guard replaces blocked Claude Code screenshots with
fixed text. A distinct warning in the Claude Code interface should identify
that action without asking the model to write a message. Claude Code documents
[`AbovePrompt`](https://code.claude.com/docs/en/plugins/mods/reference#render-sites)
for both terminal and Desktop Code sessions.

## Decision

Ship an optional Claude Code mod. The VIPI hook marks its text replacement with
`vipi/screenshotBlocked` in the MCP block metadata. The mod reads the resolved
`PostToolUse` replacement for Computer Use and draws the warning above the
prompt until the next turn. It returns the hook result unchanged.

## Alternatives and consequences

Standard hook messages may be hidden in the Desktop UI. A model-generated
message depends on whether the assistant repeats it. The optional mod uses
Claude Code's own rendering API and keeps detection and blocking in the
existing hook. Where the built-in Claude Code guard restricts settings-event
handlers, the organization must install the mod as managed.

## Validation boundary

VIPI's hook tests cover the replacement marker. Claude Code mod tests cover
terminal and Desktop render trees, clean results, raw tool output with a
lookalike marker, and warning reset between turns. Claude Code 2.1.296 and the
bundled Desktop runtime 2.1.335 verified the marked replacement and redraw
request with public VIPI examples and a stub Messages API. Visual validation
in the interactive Desktop Code tab remains open.
