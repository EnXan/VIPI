import json
from pathlib import Path
import tomllib

import pytest

from vipi import uninstall
from vipi.cli import main


def write(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content)
    return path


def test_uninstall_command_can_purge_runs(monkeypatch):
    calls = []
    monkeypatch.setattr(
        uninstall, "uninstall_installation", lambda **kwargs: calls.append(kwargs)
    )
    assert main(["uninstall"]) == 0
    assert main(["uninstall", "--purge-runs"]) == 0
    assert calls == [{"purge_runs": False}, {"purge_runs": True}]


def test_uninstall_preserves_other_config_and_scan_outputs(tmp_path, monkeypatch):
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    monkeypatch.delenv("CODEX_HOME", raising=False)
    monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)
    cache = tmp_path / "cache/vipi"
    previous_cache = tmp_path / "previous-cache"
    monkeypatch.setattr(uninstall, "cache_directory", lambda: cache)
    monkeypatch.setattr(uninstall, "gettempdir", lambda: str(tmp_path / "temp"))
    staged_cli = []
    monkeypatch.setattr(
        uninstall, "_remove_cli", lambda: staged_cli.append(True) or True
    )
    codex = write(
        tmp_path / ".codex/config.toml",
        f'''# Keep my settings
[mcp_servers.other]
command = "another-server"
[mcp_servers.vipi-screenshot-hook]
command = "old-runtime"
args = ["-m", "vipi.cua_hook", "serve", "codex"]
env = {{XDG_CACHE_HOME = "{previous_cache.as_posix()}"}}
[[hooks.PostToolUse]]
matcher = "^mcp__cua_repl__js$"
[[hooks.PostToolUse.hooks]]
type = "command"
command = "my-command"
[[hooks.PostToolUse.hooks]]
type = "mcp_tool"
server = "vipi-screenshot-hook"
tool = "inspect_screenshot"
[[hooks.PreToolUse]]
matcher = "^view_image$"
[[hooks.PreToolUse.hooks]]
type = "mcp_tool"
server = "vipi-screenshot-hook"
tool = "inspect_local_image"
''',
    )
    claude = write(
        tmp_path / ".claude.json",
        json.dumps(
            {
                "mcpServers": {
                    "vipi-screenshot-hook": {
                        "args": ["-m", "vipi.cua_hook", "serve", "claude"]
                    }
                },
                "projects": {
                    "/my-project": {
                        "mcpServers": {
                            "vipi-frame-guard": {"args": ["-m", "vipi.cua"]},
                            "other": {"command": "another-server"},
                        }
                    }
                },
            }
        ),
    )
    settings = write(
        tmp_path / ".claude/settings.json",
        json.dumps(
            {
                "state": "keep",
                "hooks": {
                    "PostToolUse": [
                        {
                            "matcher": "browser",
                            "hooks": [
                                {
                                    "type": "mcp_tool",
                                    "server": "vipi-screenshot-hook",
                                    "tool": "inspect_screenshot",
                                }
                            ],
                        }
                    ]
                },
            }
        ),
    )
    runtime = write(tmp_path / ".vipi/screenshot-guard/0.29.0/bin/runner", "old")
    model = write(cache / "ocr/model.onnx", "download")
    old_model = write(previous_cache / "vipi/wolf-defender/model", "download")
    run = write(cache / "runs/result/report.json", "scan report")
    export = write(tmp_path / "export/report.json", "user export")
    frame = write(tmp_path / "temp/vipi-frame-old/capture.png", "temporary")
    staged = write(tmp_path / ".codex/.vipi-config-old", "temporary")
    other = write(tmp_path / "temp/other/file", "unrelated")

    uninstall.uninstall_installation()

    assert staged_cli == [True]
    for deleted in (runtime, model, old_model, frame, staged):
        assert not deleted.exists()
    for kept in (run, export, other):
        assert kept.is_file()
    assert "# Keep my settings" in codex.read_text()
    assert tomllib.loads(codex.read_text()) == {
        "mcp_servers": {"other": {"command": "another-server"}},
        "hooks": {
            "PostToolUse": [
                {
                    "matcher": "^mcp__cua_repl__js$",
                    "hooks": [
                        {"type": "command", "command": "my-command"},
                    ],
                }
            ]
        },
    }
    assert json.loads(claude.read_text())["projects"]["/my-project"]["mcpServers"] == {
        "other": {"command": "another-server"},
    }
    assert json.loads(settings.read_text()) == {"state": "keep"}

    uninstall.uninstall_installation(purge_runs=True)
    assert not run.exists()
    assert export.is_file()


@pytest.mark.parametrize("shared", [False, True])
def test_claude_uninstall_removes_only_the_user_install(tmp_path, monkeypatch, shared):
    profile = tmp_path / ".claude"
    settings = write(
        profile / "settings.json",
        json.dumps(
            {
                "extraKnownMarketplaces": {
                    "vipi": {"source": {"source": "github", "repo": "EnXan/VIPI"}}
                },
                "enabledPlugins": {uninstall.PLUGIN: True},
            }
        ),
    )
    plugin_cache = profile / "plugins/cache/vipi/vipi-screenshot-warning/0.2.1"
    marker = write(plugin_cache / ".orphaned_at", "orphan")
    other = write(
        profile / "plugins/cache/other/helper/1.0/plugin.json", "other plugin"
    )
    entries = [{"scope": "user"}, *([{"scope": "project"}] if shared else [])]
    registry = write(
        profile / "plugins/installed_plugins.json",
        json.dumps(
            {
                "plugins": {uninstall.PLUGIN: entries},
            }
        ),
    )
    calls = []
    monkeypatch.setattr(uninstall, "which", lambda command: command)

    def run(command, *, check):
        calls.append(command)
        if command[2] == "uninstall":
            registry.write_text(
                json.dumps({"plugins": {uninstall.PLUGIN: entries[1:]}})
            )

    monkeypatch.setattr(uninstall.subprocess, "run", run)
    uninstall._remove_claude_plugin(settings)

    assert calls[0] == [
        "claude",
        "plugin",
        "uninstall",
        uninstall.PLUGIN,
        "--scope",
        "user",
    ]
    assert other.is_file()
    assert marker.exists() == shared
    if shared:
        assert len(calls) == 1
    else:
        assert calls[1] == [
            "claude",
            "plugin",
            "marketplace",
            "remove",
            "vipi",
            "--scope",
            "user",
        ]


def test_uninstall_preserves_an_unrelated_mcp_server_with_a_matching_name():
    servers = {uninstall.SERVER_NAME: {"args": ["-m", "another_tool"]}}
    hooks = {
        "hooks": {
            "PostToolUse": [
                {
                    "hooks": [
                        {
                            "type": "mcp_tool",
                            "server": uninstall.SERVER_NAME,
                            "tool": uninstall.TOOL_NAME,
                        },
                    ]
                }
            ]
        }
    }
    assert not uninstall._remove_servers(servers, "codex", set())
    assert not uninstall._remove_hooks(hooks, servers)
