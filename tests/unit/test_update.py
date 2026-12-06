import json
from pathlib import Path
import subprocess
import sys

import pytest

from vipi import update
from vipi.cli import main


def test_update_command_defaults_to_latest(monkeypatch):
    requested = []
    monkeypatch.setattr(update, "update_installation", requested.append)
    assert main(["update"]) == 0
    assert main(["update", "--version", "0.28.2"]) == 0
    assert requested == ["latest", "0.28.2"]


def test_clients_are_discovered_from_vipi_server_registration(tmp_path, monkeypatch):
    codex = tmp_path / "codex.toml"
    codex.write_text(
        '[mcp_servers.vipi-screenshot-hook]\nargs = ["-m", "vipi.cua_hook", "serve", "codex"]\n'
    )
    claude = tmp_path / "claude.json"
    claude.write_text('{"mcpServers":{"vipi-screenshot-hook":{"args":["-m","other"]}}}')
    monkeypatch.setattr(update, "codex_config_path", lambda: codex)
    monkeypatch.setattr(
        update, "claude_config_paths", lambda: (claude, tmp_path / "settings.json")
    )
    assert update._configured_clients() == ["codex"]


def marketplace_settings(path):
    settings = {
        "enabledPlugins": {update.PLUGIN: True},
        "extraKnownMarketplaces": {
            "vipi": {
                "source": {"source": "github", "repo": "EnXan/VIPI"},
                "autoUpdate": False,
            },
            "other": {"source": {"source": "github", "repo": "org/other"}},
        },
    }
    path.write_text(json.dumps(settings))
    return settings


def test_plugin_pin_and_latest_keep_the_existing_plugin(tmp_path, monkeypatch):
    path = tmp_path / "settings.json"
    original = marketplace_settings(path)
    calls = []
    monkeypatch.setattr(
        update.subprocess, "run", lambda command, **kwargs: calls.append(command)
    )

    update._update_plugin("claude", path, "v0.28.0")
    pinned = json.loads(path.read_text())
    assert pinned["extraKnownMarketplaces"]["vipi"]["source"]["ref"] == "v0.28.0"
    update._update_plugin("claude", path, None)
    assert json.loads(path.read_text()) == original
    assert calls == [
        ["claude", "plugin", "marketplace", "add", "EnXan/VIPI#v0.28.0"],
        ["claude", "plugin", "update", update.PLUGIN, "--scope", "user"],
        ["claude", "plugin", "marketplace", "add", "EnXan/VIPI"],
        ["claude", "plugin", "update", update.PLUGIN, "--scope", "user"],
    ]


def test_failed_plugin_update_restores_marketplace_source(tmp_path, monkeypatch):
    path = tmp_path / "settings.json"
    original = marketplace_settings(path)
    calls = []

    def run(command, *, check):
        calls.append(command)
        if command[2] == "update":
            raise subprocess.CalledProcessError(1, command)

    monkeypatch.setattr(update.subprocess, "run", run)
    with pytest.raises(subprocess.CalledProcessError):
        update._update_plugin("claude", path, "v0.28.0")
    assert json.loads(path.read_text()) == original
    assert calls[-1] == ["claude", "plugin", "marketplace", "add", "EnXan/VIPI"]


@pytest.mark.parametrize(
    "requested,pin,cli_command,plugin_ref",
    [
        ("latest", None, "upgrade", None),
        ("latest", "==0.28.0", "install", None),
        ("v0.28.3", None, "install", "v0.28.3"),
    ],
)
def test_updates_installed_components_before_replacing_the_cli(
    tmp_path, monkeypatch, requested, pin, cli_command, plugin_ref
):
    settings = tmp_path / "settings.json"
    marketplace_settings(settings)
    primary = {"name": update.PACKAGE, "extras": ["ocr", "detector-local"]}
    if pin:
        primary["specifier"] = pin
    calls = []
    monkeypatch.setattr(update, "which", lambda command: command)
    monkeypatch.setattr(update, "_tool_installation", lambda uv: (primary, [primary]))
    monkeypatch.setattr(
        update, "claude_config_paths", lambda: (tmp_path / "claude.json", settings)
    )
    monkeypatch.setattr(update, "_configured_clients", lambda: ["codex", "claude"])
    monkeypatch.setattr(update, "_installed_plugin", lambda path: "claude")
    monkeypatch.setattr(
        update,
        "install_published_hook",
        lambda client, package_version: calls.append((client, package_version)) or 0,
    )
    monkeypatch.setattr(
        update,
        "_update_plugin",
        lambda claude, path, ref: calls.append(("plugin", ref)),
    )
    monkeypatch.setattr(
        update.subprocess, "check_output", lambda command, text: "0.28.3\n"
    )
    monkeypatch.setattr(
        update.subprocess, "run", lambda command, check: calls.append(command)
    )

    update.update_installation(requested)

    assert calls[:3] == [
        ("codex", "0.28.3"),
        ("claude", "0.28.3"),
        ("plugin", plugin_ref),
    ]
    cli = calls[3]
    assert cli[:5] == [
        "uv",
        "tool",
        cli_command,
        "--python",
        str(Path(sys.executable).resolve()),
    ]
    if cli_command == "install":
        expected = "vipi-scanner[ocr,detector-local]"
        assert cli[-1] == (expected + ("==0.28.3" if plugin_ref else ""))
    else:
        assert cli[-1] == "vipi-scanner==0.28.3"
