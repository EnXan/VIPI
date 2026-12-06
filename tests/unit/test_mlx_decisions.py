import json
import sys
from types import SimpleNamespace

from PIL import Image
import pytest

from vipi import local_decisions, mlx_decisions


@pytest.mark.parametrize(
    ("os_version", "machine", "expected"),
    [
        ("14.8.0", "arm64", False),
        ("15.0.0", "arm64", True),
        ("15.0.0", "x86_64", False),
    ],
)
def test_mlx_support_matches_the_native_macos_wheel(
    os_version, machine, expected, monkeypatch
):
    monkeypatch.setattr(mlx_decisions.sys, "platform", "darwin")
    monkeypatch.setattr(mlx_decisions.platform, "machine", lambda: machine)
    monkeypatch.setattr(
        mlx_decisions.platform, "mac_ver", lambda: (os_version, (), machine)
    )
    assert mlx_decisions.supported() is expected


def prepare_files(directory, metadata):
    directory.mkdir(parents=True, exist_ok=True)
    for name in (
        "config.json",
        "tokenizer_config.json",
        "model.safetensors",
        *metadata.get("files", ()),
    ):
        (directory / name).write_text("{}")


def test_d1_uses_prepared_mlx_on_apple_and_keeps_legacy_cache(tmp_path, monkeypatch):
    legacy = tmp_path / "decisions" / "d1"
    mlx = mlx_decisions.model_directory(legacy)
    metadata = {**local_decisions.MODELS["d1"], "code": {}}
    monkeypatch.setitem(local_decisions.MODELS, "d1", metadata)
    monkeypatch.setattr(mlx_decisions, "supported", lambda: True)
    prepare_files(legacy, metadata)
    (legacy / "READY.json").write_text(json.dumps(metadata))
    prepare_files(mlx, metadata["mlx"])
    assert local_decisions.LocalDecisionModel("d1", legacy).runtime == "d1"

    (mlx / "READY.json").write_text(json.dumps(metadata["mlx"]))
    model = local_decisions.LocalDecisionModel("d1", legacy)
    assert model.device == "metal"
    assert model.model == metadata["mlx"]["repository"]
    assert model.identity["revision"] == metadata["mlx"]["revision"]
    with pytest.raises(ValueError, match="Rerun vipi setup"):
        model.ask({}, {})
    monkeypatch.setattr(mlx_decisions, "supported", lambda: False)
    assert local_decisions.LocalDecisionModel("d1", legacy).runtime == "d1"


@pytest.mark.skipif(
    sys.platform == "win32", reason="Apple setup uses a POSIX file lock"
)
def test_setup_marks_mlx_ready_after_preparing_environment_and_weights(
    tmp_path, monkeypatch
):
    legacy = tmp_path / "decisions" / "d1"
    mlx = mlx_decisions.model_directory(legacy)
    metadata = local_decisions.MODELS["d1"]["mlx"]
    calls = []

    def download(repository, *, revision, local_dir, allow_patterns):
        assert (repository, revision, local_dir) == (
            metadata["repository"],
            metadata["revision"],
            mlx,
        )
        assert not (mlx / "READY.json").exists()
        calls.append("weights")
        prepare_files(mlx, metadata)

    monkeypatch.setattr(mlx_decisions, "supported", lambda: True)
    monkeypatch.setattr(
        mlx_decisions, "prepare_environment", lambda path: calls.append(path)
    )
    monkeypatch.setitem(
        sys.modules, "huggingface_hub", SimpleNamespace(snapshot_download=download)
    )
    local_decisions.prepare_model("d1", legacy)
    assert calls == [mlx, "weights"]
    assert local_decisions.LocalDecisionModel("d1", legacy).runtime == "mlx"
    assert not legacy.exists()


@pytest.mark.skipif(
    sys.platform == "win32", reason="MLX uses a POSIX worker interpreter"
)
def test_worker_shares_a_process_and_recovers_after_exit(tmp_path, monkeypatch):
    directory = tmp_path / "model"
    environment = mlx_decisions.runtime_directory(directory)
    (environment / "bin").mkdir(parents=True)
    (environment / "bin/python").symlink_to(sys.executable)
    (environment / "READY").touch()
    script = tmp_path / "stub_worker.py"
    script.write_text(
        "import json, os, sys\n"
        "assert os.environ['HF_HUB_OFFLINE'] == '1'\n"
        "print('{\"ready\": true}', flush=True)\n"
        "for line in sys.stdin:\n"
        "    request = json.loads(line)\n"
        "    if request['state'].get('exit'):\n"
        "        sys.exit(1)\n"
        "    print(json.dumps({'response': request}), flush=True)\n"
    )
    monkeypatch.setattr(mlx_decisions, "WORKER", script)
    monkeypatch.setattr(mlx_decisions, "_workers", {})
    worker = mlx_decisions.worker(directory)
    try:
        response = worker.ask({}, {}, [Image.new("RGBA", (1, 1), "red")])
        assert response["images"] == [[[1, 1], "/wAA"]]
        started = worker.process
        assert mlx_decisions.worker(directory).ask({}, {}, None)["images"] == []
        assert worker.process is started
        with pytest.raises(RuntimeError, match="worker exited"):
            worker.ask({"exit": True}, {}, None)
        assert worker.ask({}, {}, None)["images"] == []
        assert worker.process is not started
    finally:
        worker.close()
