# ADR 0111 — Install the screenshot guard from PyPI

## Context

The checkout-based installer from [ADR 0108](0108-computer-use-screenshot-hooks.md)
registers the interpreter that ran it. Running that installer through
`uvx` would leave the host pointing at an environment that can disappear
when the uv cache is cleared. Users need one setup command from the
published package.
[uv tool environments](https://docs.astral.sh/uv/concepts/tools/#tool-environments)

## Decision

Add `vipi setup --computer-use codex|claude`. It uses `uv tool install`
to provision the matching published version and its screenshot dependencies
under `~/.vipi/screenshot-guard/`, using the Python interpreter running setup.
It calls the existing installer from
that interpreter. The installer prepares the fixed screenshot models
and registers the existing MCP server and hook.

## Alternatives and consequences

Using the initial interpreter works for a persistent installation, but
requires users who start with `uvx` to install the package separately.
Resolving the package during each MCP launch would move package
installation into the host startup path. The dedicated runtime keeps
setup work out of host startup and avoids changing the user's CLI
installation. Each version has its own runtime, so the active host
configuration can continue using its interpreter until a new setup succeeds.
Old runtime directories can be removed once no host configuration uses them.

## Validation boundary

The package and installer can be tested using a built wheel and a
temporary host configuration. Testing an MCP launch and checking a frame
are separate from native client hook approval and platform validation.
