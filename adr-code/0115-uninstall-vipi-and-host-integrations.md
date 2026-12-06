# ADR 0115 — Uninstall VIPI and its host integrations

## Context

The CLI, screenshot runtimes, host registrations, and Claude warning plugin
have independent installation lifecycles. Uninstalling the uv tool leaves the
other components in the user's profile. Scan runs in the model cache can
contain useful results and require a separate deletion choice.

## Decision

Add `vipi uninstall` for the user profile. Match known VIPI MCP module commands
and hook handlers. Edit the existing configuration files with the installer's
concurrency check, preserving unrelated entries and TOML comments. Use Claude
Code's user-scope uninstall commands for the plugin and marketplace. Remove
orphaned cached copies of this plugin when its installation records are gone.

Clean the versioned runtime, known cache locations, and identifiable VIPI
temporary files. Preserve the `runs` directory by default and remove it with
`--purge-runs`. User-selected output paths stay under user control. Remove the
uv tool after cleanup so an error leaves the command available for retry.

## Alternatives and consequences

Deleting whole host configuration files would remove unrelated hooks and MCP
servers. Deleting the model cache wholesale would lose saved scan artifacts.
Manually deleting all files for a Claude marketplace would bypass its plugin
registry and could remove shared installations. The uninstall uses the
profile's registration metadata and the vendor's uninstall commands to scope
the operation. Atomically modifying one config file does not make the entire
uninstall atomic. Used model cache locations remain discoverable until cache
cleanup succeeds, and completed removals are safe to retry.

## Validation boundary

Verify mixed configurations, repeated cleanup, preservation of scan outputs,
and user-scope plugin removal. Use temporary host profiles to test the real
Claude and uv commands. Native app reload and other operating systems require
separate validation.

[Claude plugin storage and orphan cleanup](https://code.claude.com/docs/en/plugins/loading)
