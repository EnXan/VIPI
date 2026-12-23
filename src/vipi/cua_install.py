"""Register the local screenshot MCP server and its PostToolUse hook."""

from importlib.metadata import version
import json
import os
from pathlib import Path
from shutil import which
import subprocess
import sys
from tempfile import NamedTemporaryFile

from .cua_hook import (
    HOST_TIMEOUT,
    LOCAL_IMAGE_TOOL,
    SERVER_NAME,
    TOOL_NAME,
    prepare_models,
)

CONFIG_TEMP_PREFIX = ".vipi-config-"


def guard_runtime_root():
    return Path.home() / ".vipi" / "screenshot-guard"


def install_published_hook(client, package_version=None):
    """Provision a persistent interpreter, including when setup runs via uvx."""
    uv = which("uv")
    if uv is None:
        raise ValueError("Install uv and run setup again.")

    package_version = package_version or version("vipi-scanner")
    runtime = guard_runtime_root() / package_version
    tools = runtime / "tools"
    package = f"vipi-scanner[ocr,detector-local,cua]=={package_version}"
    print("Preparing the local screenshot guard runtime.", flush=True)
    installed = subprocess.run(
        [uv, "tool", "install", "--quiet", "--python", sys.executable, package],
        env=dict(
            os.environ, UV_TOOL_DIR=str(tools), UV_TOOL_BIN_DIR=str(runtime / "bin")
        ),
        check=False,
    )
    if installed.returncode:
        return installed.returncode

    python = "Scripts/python.exe" if os.name == "nt" else "bin/python"
    return subprocess.run(
        [
            str(tools / "vipi-scanner" / python),
            "-m",
            "vipi.cua_hook",
            "install",
            client,
        ],
        check=False,
    ).returncode


def _read(path):
    try:
        return path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return None


def _write(path, value, original):
    if value == original:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(
        mode="w",
        encoding="utf-8",
        dir=path.parent,
        prefix=CONFIG_TEMP_PREFIX,
        delete=False,
    ) as temporary:
        staged = Path(temporary.name)
        try:
            temporary.write(value)
            temporary.close()
            if _read(path) != original:
                raise ValueError(
                    f"{path} changed while VIPI was updating it. Retry the command."
                )
            staged.replace(path)
        finally:
            staged.unlink(missing_ok=True)


def _server_config(client):
    config = {
        "command": sys.executable,
        "args": ["-m", "vipi.cua_hook", "serve", client],
    }
    if os.environ.get("XDG_CACHE_HOME"):
        config["env"] = {"XDG_CACHE_HOME": os.environ["XDG_CACHE_HOME"]}
    if client == "codex":
        config.update(
            startup_readiness="connection",
            tool_timeout_sec=HOST_TIMEOUT,
        )
    else:
        config["type"] = "stdio"
    return config


def _register_server(servers, client):
    config = _server_config(client)
    existing = servers.get(SERVER_NAME)
    if existing is None:
        servers[SERVER_NAME] = config
    elif existing.get("args") == config["args"]:
        # Releases before 0.31.0 kept Codex from starting without the guard.
        existing.pop("required", None)
        existing.update(config)
    else:
        raise ValueError(f"The MCP server name {SERVER_NAME!r} is already in use.")


def _register_hook(
    config,
    matcher,
    *,
    event="PostToolUse",
    tool=TOOL_NAME,
    arguments=None,
    status="Checking screenshot with VIPI",
):
    groups = config.setdefault("hooks", {}).setdefault(event, [])
    handler = {
        "type": "mcp_tool",
        "server": SERVER_NAME,
        "tool": tool,
        "input": {"tool_response": "${tool_response}"}
        if arguments is None
        else arguments,
        "timeout": HOST_TIMEOUT,
        "statusMessage": status,
    }
    for group in groups:
        if group.get("matcher") == matcher:
            for existing in group.get("hooks", []):
                if (
                    existing.get("server") == SERVER_NAME
                    and existing.get("tool") == tool
                ):
                    existing.update(handler)
                    return
    groups.append({"matcher": matcher, "hooks": [handler]})


def codex_config_path():
    root = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")
    return (root / "config.toml").resolve()


def _configure_codex():
    import tomlkit

    path = codex_config_path()
    original = _read(path)
    config = tomlkit.parse(original or "")
    features = config.get("features", {})
    if features.get("hooks", features.get("codex_hooks")) is False:
        raise ValueError("Codex hooks are disabled in config.toml.")
    _register_server(config.setdefault("mcp_servers", {}), "codex")
    _register_hook(config, "^mcp__cua_repl__js$")
    _register_hook(
        config,
        "^view_image$",
        event="PreToolUse",
        tool=LOCAL_IMAGE_TOOL,
        arguments={"tool_input": "${tool_input}", "cwd": "${cwd}"},
    )
    return [(path, tomlkit.dumps(config), original)]


def claude_config_paths():
    custom = os.environ.get("CLAUDE_CONFIG_DIR")
    root = Path(custom or Path.home() / ".claude")
    mcp_path = ((root if custom else Path.home()) / ".claude.json").resolve()
    return mcp_path, (root / "settings.json").resolve()


def _configure_claude():
    mcp_path, settings_path = claude_config_paths()
    mcp_original, settings_original = _read(mcp_path), _read(settings_path)
    mcp = json.loads(mcp_original or "{}")
    settings = json.loads(settings_original or "{}")
    if settings.get("disableAllHooks") is True:
        raise ValueError("Claude Code hooks are disabled in settings.json.")
    _register_server(mcp.setdefault("mcpServers", {}), "claude")
    _register_hook(settings, "^mcp__computer[-_]use__.*$")
    _register_hook(settings, "^mcp__Claude_Browser__.*$")
    # Read opens images by content, so its results are matched, not file names.
    _register_hook(settings, "^Read$", status="Checking opened file with VIPI")
    return [
        (mcp_path, json.dumps(mcp, indent=2) + "\n", mcp_original),
        (settings_path, json.dumps(settings, indent=2) + "\n", settings_original),
    ]


def install_hook(client):
    # Validate the config before downloads and reread it after model preparation.
    configure = _configure_codex if client == "codex" else _configure_claude
    configure()
    prepare_models()
    for path, updated, original in configure():
        _write(path, updated, original)
