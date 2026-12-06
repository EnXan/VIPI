"""Update a uv-managed VIPI installation and its active host integrations."""

import json
from pathlib import Path
import re
from shutil import which
import subprocess
import sys
import tomllib

from .cua_install import (
    SERVER_NAME,
    _read,
    _write,
    claude_config_paths,
    codex_config_path,
    install_published_hook,
)

PACKAGE = "vipi-scanner"
MARKETPLACE = "vipi"
REPOSITORY = "EnXan/VIPI"
PLUGIN = "vipi-screenshot-warning@vipi"
READ_VERSION = f"from importlib.metadata import version;print(version({PACKAGE!r}))"


def _version(value):
    value = value.removeprefix("v")
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", value):
        raise ValueError("Use --version latest or a release version such as 0.29.0.")
    return value


def _tool_installation(uv):
    tools = Path(subprocess.check_output([uv, "tool", "dir"], text=True).strip())
    if Path(sys.prefix).resolve() != (tools / PACKAGE).resolve():
        raise ValueError(
            "Install VIPI with `uv tool install vipi-scanner` to use vipi update."
        )

    receipt = Path(sys.prefix) / "uv-receipt.toml"
    requirements = (
        tomllib.loads(_read(receipt) or "").get("tool", {}).get("requirements", [])
    )
    primary = next((item for item in requirements if item.get("name") == PACKAGE), {})
    if not primary or primary.keys() - {"name", "extras", "specifier"}:
        raise ValueError("vipi update requires a PyPI installation of vipi-scanner.")
    return primary, requirements


def _configured_clients():
    claude_mcp, _ = claude_config_paths()
    codex = tomllib.loads(_read(codex_config_path()) or "").get("mcp_servers", {})
    claude = json.loads(_read(claude_mcp) or "{}").get("mcpServers", {})
    return [
        client
        for client, servers in (("codex", codex), ("claude", claude))
        if servers.get(SERVER_NAME, {}).get("args")
        == ["-m", "vipi.cua_hook", "serve", client]
    ]


def _installed_plugin(settings_path):
    settings = json.loads(_read(settings_path) or "{}")
    if PLUGIN not in settings.get("enabledPlugins", {}):
        return None
    claude = which("claude")
    if not claude:
        raise ValueError(
            "Install the Claude Code CLI to update the VIPI warning plugin."
        )
    installed = json.loads(
        subprocess.check_output([claude, "plugin", "list", "--json"], text=True)
    )
    if any(
        item.get("id") == PLUGIN and item.get("scope") == "user" for item in installed
    ):
        return claude
    return None


def _marketplace_source(settings):
    source = (
        settings.get("extraKnownMarketplaces", {})
        .get(MARKETPLACE, {})
        .get("source", {})
    )
    if (
        source.get("source") != "github"
        or source.get("repo", "").lower() != REPOSITORY.lower()
    ):
        raise ValueError(
            "The VIPI warning plugin requires the user marketplace EnXan/VIPI."
        )
    return source


def _pin_marketplace(path, old_ref, new_ref):
    original = _read(path)
    settings = json.loads(original or "{}")
    source = _marketplace_source(settings)
    if source.get("ref") != old_ref:
        raise ValueError(
            "The VIPI marketplace changed during the update. Run vipi update again."
        )
    if new_ref is None:
        source.pop("ref", None)
    else:
        source["ref"] = new_ref
    _write(path, json.dumps(settings, indent=2) + "\n", original)


def _refresh_marketplace(claude, ref, *, check=True):
    source = f"{REPOSITORY}#{ref}" if ref else REPOSITORY
    subprocess.run([claude, "plugin", "marketplace", "add", source], check=check)


def _update_plugin(claude, settings_path, ref):
    settings = json.loads(_read(settings_path) or "{}")
    previous_ref = _marketplace_source(settings).get("ref")
    changed = previous_ref != ref
    if changed:
        _pin_marketplace(settings_path, previous_ref, ref)
    refreshed = False
    try:
        if changed:
            _refresh_marketplace(claude, ref)
            refreshed = True
        else:
            subprocess.run(
                [claude, "plugin", "marketplace", "update", MARKETPLACE], check=True
            )
        subprocess.run(
            [claude, "plugin", "update", PLUGIN, "--scope", "user"], check=True
        )
    except (OSError, subprocess.CalledProcessError, KeyboardInterrupt):
        if changed:
            _pin_marketplace(settings_path, ref, previous_ref)
            if refreshed:
                _refresh_marketplace(claude, previous_ref, check=False)
        raise


def update_installation(requested):
    latest = requested == "latest"
    target = None if latest else _version(requested)
    uv = which("uv")
    if not uv:
        raise ValueError("Install uv to update VIPI.")
    primary, requirements = _tool_installation(uv)
    replace_requirement = not latest or bool(primary.get("specifier"))
    if replace_requirement and len(requirements) != 1:
        raise ValueError(
            "Change the version of this custom installation with uv tool install."
        )
    _, settings_path = claude_config_paths()
    clients = _configured_clients()
    claude = _installed_plugin(settings_path)
    if claude:
        _marketplace_source(json.loads(_read(settings_path) or "{}"))

    python = str(Path(sys.executable).resolve())
    requirement = PACKAGE if latest else f"{PACKAGE}=={target}"
    resolved = subprocess.check_output(
        [
            uv,
            "run",
            "--no-project",
            "--isolated",
            "--python",
            python,
            "--refresh-package",
            PACKAGE,
            "--with",
            requirement,
            "python",
            "-c",
            READ_VERSION,
        ],
        text=True,
    ).strip()
    selected = _version(resolved)
    if target and target != selected:
        raise ValueError(f"Requested VIPI {target}, but uv selected {selected}.")
    release = tuple(map(int, selected.split(".")))
    if claude and release < (0, 27, 0):
        raise ValueError(
            "The Claude warning plugin is available from VIPI 0.27.0 onward."
        )
    if clients and release < (0, 26, 0):
        raise ValueError("The screenshot guard is available from VIPI 0.26.0 onward.")

    print(f"Updating VIPI to {selected}.", flush=True)
    for client in clients:
        if install_published_hook(client, package_version=selected):
            raise ValueError(
                f"Could not update the {client} screenshot guard. Run vipi update again."
            )
    if claude:
        _update_plugin(claude, settings_path, None if latest else f"v{selected}")

    if replace_requirement:
        extra_names = primary.get("extras", [])
        extras = f"[{','.join(extra_names)}]" if extra_names else ""
        package = f"{PACKAGE}{extras}" + ("" if latest else f"=={selected}")
        command = [uv, "tool", "install", "--python", python, "--upgrade", package]
    else:
        command = [uv, "tool", "upgrade", "--python", python, f"{PACKAGE}=={selected}"]
    subprocess.run(command, check=True)
    actual = subprocess.check_output(
        [sys.executable, "-c", READ_VERSION], text=True
    ).strip()
    if actual != selected:
        raise ValueError(
            f"VIPI installed {actual} instead of {selected}. Run vipi update again to sync the guards."
        )
    print(f"VIPI {actual} is installed.", flush=True)
    if clients or claude:
        print(
            "Restart the clients and start new local sessions to use the updates.",
            flush=True,
        )
