# ADR 0114 — Update VIPI and its host integrations together

## Context

The CLI, versioned screenshot runtimes, and Claude warning mod are installed
through separate mechanisms. Updating the CLI alone leaves the hook pointing
to the previous runtime. The user requested an update command for the latest
release or a specified VIPI release.

## Decision

`vipi update` resolves a published VIPI package using uv and discovers VIPI's
existing screenshot registrations in the current user profile. The screenshot
installer provisions the selected version before switching each host config.
The Claude CLI updates the user-installed VIPI plugin using the official
marketplace. An exact package version uses the companion plugin in the matching
GitHub tag. Latest follows the default marketplace branch. Claude's documented
`extraKnownMarketplaces` entry stores that source. The update applies to a
PyPI VIPI CLI installed by `uv tool`.

Update the CLI after the integrations so a failed refresh can be retried from
the original CLI. Use uv upgrade for an unpinned installation and reinstall
to change its version requirement while retaining VIPI extras. The exact
version change supports the standard one-package VIPI tool installation.
Report failures and verify the installed CLI version before reporting success.

## Alternatives and consequences

Updating only the CLI leaves the screenshot runtime untouched. Editing Claude's
cached plugin files would bypass its normal package lifecycle and policy checks.
The updater delegates installation to the package managers. The Claude user
marketplace is pinned across sessions for an exact release; latest removes
that pin. Component updates complete independently, so interruption can leave
some integrations updated. Rerunning the command refreshes them again.

## Validation boundary

Tests cover configured-host discovery, explicit releases and latest, and
plugin-source verification and failure handling. A real package-manager probe
uses temporary uv and Claude profiles. Native session reload and platform
behavior require client-specific verification.

[uv tools](https://docs.astral.sh/uv/guides/tools/#upgrading-tools)
· [Claude marketplace sources](https://code.claude.com/docs/en/plugins/marketplace-reference#marketplace-sources)
