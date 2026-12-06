"""Remove VIPI installations and their user-level integrations."""

import json
import os
from pathlib import Path
from shutil import rmtree, which
import subprocess
import sys
from tempfile import gettempdir

import tomlkit

from .config import cache_directory
from .cua_hook import LOCAL_IMAGE_TOOL, SERVER_NAME, TOOL_NAME
from .cua_install import (
    CONFIG_TEMP_PREFIX,
    _read,
    _write,
    claude_config_paths,
    codex_config_path,
    guard_runtime_root,
)
from .update import MARKETPLACE, PACKAGE, PLUGIN, REPOSITORY

FRAME_SERVER = "vipi-frame-guard"
TEMP_PREFIXES = ("vipi-frame-", "vipi-image-", "vipi-svg-")


def _remove_path(path):
    if path.is_symlink() or path.is_file():
        path.unlink(missing_ok=True)
    elif path.is_dir():
        rmtree(path)


def _remove_empty_dir(path):
    if path.is_dir() and not path.is_symlink() and not any(path.iterdir()):
        path.rmdir()


def _remove_servers(servers, client, caches):
    expected = {
        SERVER_NAME: ["-m", "vipi.cua_hook", "serve", client],
        FRAME_SERVER: ["-m", "vipi.cua"],
    }
    changed = False
    for name, args in expected.items():
        server = servers.get(name, {})
        if server.get("args") != args:
            continue
        cache = server.get("env", {}).get("XDG_CACHE_HOME")
        if isinstance(cache, str) and Path(cache).is_absolute():
            caches.add(Path(cache).resolve() / "vipi")
        del servers[name]
        changed = True
    return changed


def _remove_hooks(config, servers):
    if SERVER_NAME in servers:
        return False
    hooks = config.get("hooks", {})
    changed = _remove_hook(hooks, "PreToolUse", LOCAL_IMAGE_TOOL)
    changed |= _remove_hook(hooks, "PostToolUse", TOOL_NAME)
    if changed and not hooks:
        del config["hooks"]
    return changed


def _remove_hook(hooks, event, tool):
    groups = hooks.get(event, [])
    changed = False
    for index in reversed(range(len(groups))):
        handlers = groups[index].get("hooks", [])
        removed = False
        for number in reversed(range(len(handlers))):
            handler = handlers[number]
            if (
                handler.get("type") == "mcp_tool"
                and handler.get("server") == SERVER_NAME
                and handler.get("tool") == tool
            ):
                del handlers[number]
                removed = True
        if removed and not handlers:
            del groups[index]
        changed |= removed
    if changed and not groups:
        del hooks[event]
    return changed


def _host_config_changes(codex_path, claude_mcp_path, claude_settings_path):
    codex_original = _read(codex_path)
    mcp_original = _read(claude_mcp_path)
    settings_original = _read(claude_settings_path)
    codex = tomlkit.parse(codex_original or "")
    claude_mcp = json.loads(mcp_original or "{}")
    settings = json.loads(settings_original or "{}")
    caches = {cache_directory()}
    changes = []

    codex_servers = codex.get("mcp_servers", {})
    codex_changed = _remove_servers(codex_servers, "codex", caches)
    if codex_changed and not codex_servers:
        del codex["mcp_servers"]
    codex_changed |= _remove_hooks(codex, codex_servers)
    if codex_changed:
        changes.append((codex_path, tomlkit.dumps(codex), codex_original))

    claude_servers = claude_mcp.get("mcpServers", {})
    mcp_changed = _remove_servers(claude_servers, "claude", caches)
    for project in claude_mcp.get("projects", {}).values():
        mcp_changed |= _remove_servers(project.get("mcpServers", {}), "claude", caches)
    if mcp_changed:
        changes.append(
            (claude_mcp_path, json.dumps(claude_mcp, indent=2) + "\n", mcp_original)
        )
    if _remove_hooks(settings, claude_servers):
        changes.append(
            (
                claude_settings_path,
                json.dumps(settings, indent=2) + "\n",
                settings_original,
            )
        )
    return changes, caches


def _is_vipi_source(source):
    kind = source.get("source")
    if kind == "github":
        return source.get("repo", "").lower() == REPOSITORY.lower()
    if kind == "git":
        repo = REPOSITORY.lower()
        return source.get("url", "").lower().removesuffix(".git") in {
            f"https://github.com/{repo}",
            f"git@github.com:{repo}",
            f"ssh://git@github.com/{repo}",
        }
    return False


def _plugin_records(plugins):
    return json.loads(_read(plugins / "installed_plugins.json") or "{}").get(
        "plugins", {}
    )


def _remove_claude_plugin(settings_path):
    settings = json.loads(_read(settings_path) or "{}")
    marketplaces = settings.get("extraKnownMarketplaces", {})
    source = marketplaces.get(MARKETPLACE, {}).get("source", {})
    if source and not _is_vipi_source(source):
        return
    plugins = settings_path.parent / "plugins"
    records = _plugin_records(plugins)
    known = json.loads(_read(plugins / "known_marketplaces.json") or "{}")
    registered_source = source or known.get(MARKETPLACE, {}).get("source", {})
    if registered_source and not _is_vipi_source(registered_source):
        return
    official = bool(registered_source)
    if official:
        user_install = any(
            entry.get("scope") == "user" for entry in records.get(PLUGIN, [])
        )
        other_installs = any(
            name.endswith(f"@{MARKETPLACE}")
            and any(name != PLUGIN or entry.get("scope") != "user" for entry in entries)
            for name, entries in records.items()
        )
        remove_marketplace = bool(source) and not other_installs
        if user_install or remove_marketplace:
            claude = which("claude")
            if not claude:
                raise ValueError(
                    "Install the Claude Code CLI to remove the VIPI plugin and marketplace, then retry."
                )
            if user_install:
                subprocess.run(
                    [claude, "plugin", "uninstall", PLUGIN, "--scope", "user"],
                    check=True,
                )
            if remove_marketplace:
                subprocess.run(
                    [
                        claude,
                        "plugin",
                        "marketplace",
                        "remove",
                        MARKETPLACE,
                        "--scope",
                        "user",
                    ],
                    check=True,
                )
            records = _plugin_records(plugins)

    # Claude retains old copies for running sessions. Remove only orphaned VIPI
    # copies after its installation records have been released.
    cache = plugins / "cache" / MARKETPLACE / PLUGIN.split("@")[0]
    if records.get(PLUGIN) or cache.resolve() != cache or not cache.is_dir():
        return
    for version in cache.iterdir():
        if not version.is_symlink() and (version / ".orphaned_at").is_file():
            _remove_path(version)
    _remove_empty_dir(cache)
    _remove_empty_dir(cache.parent)


def _remove_caches(caches, purge_runs):
    for cache in sorted(caches):
        if not cache.is_dir() or cache.is_symlink():
            continue
        for child in cache.iterdir():
            if child.name != "runs" or purge_runs:
                _remove_path(child)
        _remove_empty_dir(cache)


def _owned_temporary(path):
    return not path.is_symlink() and (
        not hasattr(os, "getuid") or path.lstat().st_uid == os.getuid()
    )


def _remove_temporary_files(config_dirs):
    for path in Path(gettempdir()).iterdir():
        if (
            path.name.startswith(TEMP_PREFIXES)
            and path.is_dir()
            and _owned_temporary(path)
        ):
            _remove_path(path)
    for directory in config_dirs:
        for path in directory.glob(f"{CONFIG_TEMP_PREFIX}*"):
            if path.is_file() and _owned_temporary(path):
                path.unlink(missing_ok=True)


def _remove_cli():
    uv = which("uv")
    if uv is None:
        if (Path(sys.prefix) / "uv-receipt.toml").is_file():
            raise ValueError("Install uv to remove the VIPI CLI, then retry.")
        return False
    tools = Path(subprocess.check_output([uv, "tool", "dir"], text=True).strip())
    if not (tools / PACKAGE / "uv-receipt.toml").is_file():
        return False
    subprocess.run([uv, "tool", "uninstall", PACKAGE], check=True)
    return True


def uninstall_installation(*, purge_runs=False):
    codex = codex_config_path()
    claude_mcp, claude_settings = claude_config_paths()
    _remove_claude_plugin(claude_settings)
    changes, caches = _host_config_changes(codex, claude_mcp, claude_settings)
    _remove_caches(caches, purge_runs)
    for path, updated, original in changes:
        _write(path, updated, original)
    runtime = guard_runtime_root()
    _remove_path(runtime)
    _remove_empty_dir(runtime.parent)
    _remove_temporary_files({codex.parent, claude_mcp.parent, claude_settings.parent})
    removed_cli = _remove_cli()
    print("VIPI integrations and cache removed.", flush=True)
    print(
        "VIPI CLI uninstalled."
        if removed_cli
        else "Use the original package manager to remove any VIPI CLI installed outside uv.",
        flush=True,
    )
