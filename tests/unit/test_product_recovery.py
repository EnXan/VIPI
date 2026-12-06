"""Mode isolation, shared recovery and local decision contracts."""

from dataclasses import asdict
import hashlib
import json
import socket

from PIL import Image
import pytest

from vipi.config import ScanOptions
from vipi.ocr.recovery import pipeline as recovery_pipeline
from vipi.ocr.recovery.tiles import recover_with_tiles
from vipi.ocr.measured_transforms import orientation_view
from vipi.storage.ocr import RunStore


@pytest.mark.parametrize(
    "mode,decision,ocr",
    [
        ("quality", "clef-flash", "ppocr-v6"),
        ("balanced", "d1", "ppocr-v6-small"),
        ("speed", "d1", "ppocr-v6-tiny"),
        ("fast", "d1", "ppocr-v6-tiny"),
    ],
)
def test_full_local_mode_resolves_both_model_roles(mode, decision, ocr):
    options = ScanOptions(ocr_mode=mode)
    assert options.resolved_ocr_model == ocr
    assert options.resolved_decision_provider == options.resolved_detector == decision
    assert set(options.detection_options()["thresholds"]["signals"]) == {decision}


@pytest.mark.parametrize(
    "options",
    [
        {"ocr_execution_mode": "local", "decision_provider": "openai"},
        {"ocr_execution_mode": "local", "detector": "jev"},
        {"ocr_execution_mode": "cloud", "decision_provider": "d1"},
        {"ocr_execution_mode": "cloud", "detector": "wolf-defender"},
    ],
)
def test_mixed_execution_is_rejected_before_any_provider(options, monkeypatch):
    monkeypatch.setattr(
        socket,
        "create_connection",
        lambda *a, **k: pytest.fail("No network during routing"),
    )
    with pytest.raises(ValueError, match="conflicts with --modus"):
        ScanOptions(**options)


def test_cloud_provider_choices_are_independent_of_cloud_ocr():
    options = ScanOptions(
        ocr_execution_mode="cloud", ocr_provider="mistral", decision_provider="jev"
    )
    assert options.resolved_ocr_model == "mistral-ocr-4-1"
    assert options.resolved_detector == options.resolved_decision_provider == "jev"


def test_missing_review_key_stops_before_billable_cloud_ocr(tmp_path, monkeypatch):
    from vipi.scanner import scan

    source = tmp_path / "input.png"
    Image.new("RGB", (32, 24)).save(source)
    monkeypatch.setenv("OPENAI_API_KEY", "")
    monkeypatch.setenv("TYPESAFE_API_KEY", "fixture-key")
    monkeypatch.setenv("GOOGLE_CLOUD_API_KEY", "fixture-key")
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))
    monkeypatch.setattr(
        socket,
        "create_connection",
        lambda *a, **k: pytest.fail("No request before credential validation"),
    )
    report = scan(
        [source], ocr_execution_mode="cloud", detector="jev", decision_provider="openai"
    )
    assert report["summary"]["not_scanned"] == 1
    assert "OPENAI_API_KEY for OCR decisions" in report["errors"][0]["error"]


def test_local_injection_and_visual_review_use_only_the_supplied_local_runtime(
    tmp_path, monkeypatch
):
    from vipi.detection.providers.local import LocalDecisionProvider
    from vipi.ocr.recovery.decision_adapters import LocalDecider

    monkeypatch.setattr(
        socket,
        "create_connection",
        lambda *a, **k: pytest.fail("Local must stay offline"),
    )
    calls = []

    class Runtime:
        model = "local-fixture"
        identity = {"revision": "fixture"}
        device = "mps"

        def ask(self, state, questions, images=None):
            calls.append((state, questions, images))
            return {
                "answers": {
                    name: {
                        "type": q["type"],
                        **(
                            {
                                "choice": {
                                    "completeness": "complete",
                                    "reviewability": "sufficient",
                                    "repair": "none",
                                }.get(name, next(iter(q.get("criteria", {})), "ready")),
                                "confidence": 0.9,
                            }
                            if q["type"] == "choice"
                            else {"noul": 0.8}
                        ),
                    }
                    for name, q in questions.items()
                }
            }

    runtime = Runtime()
    review = LocalDecider("d1", tmp_path, runtime=runtime)
    result = review.assess(
        Image.new("RGB", (300, 300)), {"text": "source text"}, tmp_path / "review"
    )
    assert result["estimated_usd"] == 0
    assert calls[0][0]["image_order"] == ["<original-image>"]
    assert len(calls[0][2]) == 1
    provider = LocalDecisionProvider("d1", tmp_path, runtime=runtime)
    assert (
        provider.check({"untrusted_evidence": {"text": "source text"}})["probability"]
        == 0.8
    )
    assert len(calls) == 2


def test_local_comparison_uses_original_and_candidate_with_complete_text_groups(
    tmp_path,
):
    from vipi.ocr.recovery.decision_adapters import LocalDecider

    class Runtime:
        model = "local-fixture"
        device = "mps"

        def __init__(self):
            self.images = []

        def ask(self, state, questions, images=None):
            self.images.append((state, images))
            return {
                "answers": {
                    "comparison": {
                        "type": "choice",
                        "choice": "equivalent",
                        "confidence": 0.9,
                    }
                }
            }

    runtime = Runtime()
    review = LocalDecider("d1", tmp_path, runtime=runtime)
    original = Image.new("RGB", (1800, 1200))
    incumbent = {
        "id": "0001",
        "text": "source transcription",
        "raster": original,
        "groups": [{"text": "source transcription", "box": [1, 2, 3, 4]}],
        "step": {"regions": []},
    }
    candidate = {
        "id": "0002",
        "text": "candidate transcription",
        "raster": Image.new("RGB", (3600, 2400)),
        "groups": [{"text": "candidate transcription", "box": [1, 2, 3, 4]}],
        "step": {"regions": []},
    }

    review.compare(original, incumbent, candidate, tmp_path / "compare")

    state, images = runtime.images[0]
    assert state["image_order"] == ["<source-image>", "<candidate-image>"]
    assert state["incumbent"]["image"] == "<source-image>"
    assert state["candidate"]["image"] == "<candidate-image>"
    assert state["incumbent"]["text_groups"] == ["source transcription"]
    assert state["candidate"]["text_groups"] == ["candidate transcription"]
    assert all("box" not in group for group in state["incumbent"]["text_groups"])
    assert len(images) == 2
    assert all(max(image.size) <= 512 for image in images)
    saved_request = json.loads((tmp_path / "compare" / "request.json").read_text())
    assert saved_request["ocr_mode"] == "quality"
    assert saved_request["decision_device"] == "mps"
    assert saved_request["preview_maximum"] == 512
    assert set(map(tuple, saved_request["submitted_image_sizes"].values())) == {
        (512, 341)
    }


def test_local_scan_requires_prepared_pinned_code_and_never_downloads(
    tmp_path, monkeypatch
):
    from vipi.local_decisions import LocalDecisionModel, MODELS

    monkeypatch.setattr(
        socket, "create_connection", lambda *a, **k: pytest.fail("No downloads in scan")
    )
    code = b"# pinned fixture\n"
    monkeypatch.setitem(
        MODELS,
        "d1",
        {
            "runtime": "d1",
            "repository": "fixture/d1",
            "revision": "fixed",
            "code": {"model.py": hashlib.sha256(code).hexdigest()},
        },
    )
    with pytest.raises(ValueError, match="vipi setup"):
        LocalDecisionModel("d1", tmp_path)
    for name in ("config.json", "tokenizer_config.json", "model.safetensors"):
        (tmp_path / name).write_text("{}")
    (tmp_path / "READY.json").write_text(json.dumps({"revision": "fixed"}))
    (tmp_path / "model.py").write_bytes(code)
    assert LocalDecisionModel("d1", tmp_path).model == "fixture/d1"
    (tmp_path / "model.py").write_text("changed")
    with pytest.raises(ValueError, match="pinned revision"):
        LocalDecisionModel("d1", tmp_path)


def test_weak_boxes_do_not_trigger_small_text_tiles(tmp_path):
    original = Image.new("RGB", (400, 300))
    region = {
        "text": "KEEP",
        "confidence": 0.4,
        "input_polygon": [[10, 10], [60, 10], [60, 15], [10, 15]],
    }
    selected = {"text": "KEEP", "groups": [region], "step": {"regions": [region]}}
    result = recover_with_tiles(original, selected, None, None, [], None)
    assert result[0] == "KEEP" and not result[3]["triggered"]


def test_unscored_cloud_page_boxes_do_not_launch_unusable_tile_requests():
    original = Image.new("RGB", (2100, 300))
    region = {
        "text": "KEEP",
        "confidence": 0.0,
        "input_polygon": [[0, 0], [2100, 0], [2100, 300], [0, 300]],
    }
    selected = {
        "text": "KEEP",
        "groups": [region],
        "step": {"full_page_text": True, "regions": [region]},
    }
    result = recover_with_tiles(original, selected, None, None, [], None)
    assert result[0] == "KEEP"
    assert result[3]["skipped"] == "full_page_geometry_has_no_confident_tokens"


def test_tiles_preserve_incumbent_words_and_use_the_original_source(tmp_path):
    original = Image.new("RGB", (2100, 80), "red")
    view = orientation_view(*original.size)
    region = {
        "text": "KEEP",
        "confidence": 0.99,
        "polygon": [[10, 10], [60, 10], [60, 30], [10, 30]],
        "input_polygon": [[10, 10], [60, 10], [60, 30], [10, 30]],
    }
    step = {
        "id": "0001",
        "regions": [region],
        "text": "KEEP",
        "transformation": asdict(view),
    }
    selected = {"text": "KEEP", "groups": [region], "step": step}

    class Engine:
        def recognize(self, image):
            assert image.getpixel((0, 0)) == (255, 0, 0)
            return {
                "text": "DROP",
                "regions": [
                    {
                        "text": "DROP",
                        "confidence": 1.0,
                        "polygon": [[10, 10], [60, 10], [60, 30], [10, 30]],
                    }
                ],
            }

    store = RunStore(tmp_path, "fixture")
    result = recover_with_tiles(
        original, selected, Engine(), store, [{"step": step}], None
    )
    assert result[0] == "KEEP"
    assert result[3]["triggered"] and not result[3]["selected"]
    assert result[3]["tile_count"] == len(result[2]) == 3


@pytest.mark.parametrize(
    "mode,route,scales",
    [
        ("speed", "no_signal", []),
        ("fast", "no_signal", []),
        ("balanced", "no_signal", [1.5]),
        ("quality", "no_signal", [1.5]),
        (None, "no_signal", [1.5]),
        ("speed", "inspect", [2, 1.5]),
        ("speed", "unresolved", [2, 1.5]),
    ],
)
def test_only_clear_speed_scans_skip_the_resolution_probe(
    mode, route, scales, tmp_path, monkeypatch
):
    from vipi.ocr import session as ocr_session

    source = tmp_path / "source.png"
    Image.new("RGB", (400, 300), "white").save(source)
    text = "This ordinary label contains enough readable text for the original OCR."

    class Engine:
        def recognize(self, image):
            return {
                "text": text,
                "regions": [
                    {
                        "text": text,
                        "confidence": 0.99,
                        "polygon": [[10, 20], [350, 20], [350, 40], [10, 40]],
                    }
                ],
            }

    class Decider:
        provider = "d1"
        model = "local-fixture"

        def assess(self, *args):
            assert route != "no_signal"
            answers = {
                "completeness": "complete",
                "reviewability": "sufficient",
                "repair": "none",
            }
            return {
                "response": {
                    "answers": {
                        name: {"type": "choice", "choice": value, "confidence": 1.0}
                        for name, value in answers.items()
                    }
                }
            }

        def compare(self, *args):
            pytest.fail("The scaled fixture returns the same text")

    monkeypatch.setattr(
        "vipi.ocr.recovery.selection.route_extended",
        lambda *args: {"route": route, "signals": [], "unavailable": []},
    )
    if mode is None:
        result = recovery_pipeline.extract(
            source,
            "ppocr-v6-tiny",
            engine=Engine(),
            decider=Decider(),
            runs_dir=tmp_path / "runs",
        )
    else:
        monkeypatch.setattr(ocr_session, "validate_model", lambda *args, **kwargs: None)
        with ocr_session.OcrSession(
            tmp_path / "cache", mode=mode, decider=Decider()
        ) as session:
            monkeypatch.setattr(session.pool, "engine", Engine)
            result = session.extract(source).to_dict()

    assert result["text"] == text
    assert [
        v["plan"]["scale"] for v in result["variants"] if "scale" in v["plan"]
    ] == scales
    assert result["selection"]["ocr_incomplete"] is (
        None if route == "no_signal" else False
    )
    if route == "no_signal":
        assert result["selection"]["decisions"] == []
        assert (
            result["cost"]["selection_api_calls"]
            == result["cost"]["estimated_usd"]
            == 0
        )


@pytest.mark.parametrize(
    "candidate, outcome, expected_text, expected_calls",
    [
        ("NEW WORDS", "improved", "KEEP", ["assessment"]),
        ("KEEP NEW WORDS", "equivalent", "KEEP", ["assessment", "comparison"]),
        (
            "KEEP NEW WORDS",
            "improved",
            "KEEP NEW WORDS",
            ["assessment", "comparison", "assessment"],
        ),
    ],
)
def test_upscale_checks_token_retention_before_visual_review(
    tmp_path, monkeypatch, candidate, outcome, expected_text, expected_calls
):
    source = tmp_path / "source.png"
    Image.new("RGB", (128, 96), "white").save(source)

    class Engine:
        def recognize(self, image):
            text = candidate if image.width == 256 else "KEEP"
            return {
                "text": text,
                "regions": [
                    {
                        "text": text,
                        "confidence": 0.99,
                        "polygon": [[10, 10], [90, 10], [90, 40], [10, 40]],
                    }
                ],
            }

    def response(**choices):
        return {
            "response": {
                "answers": {
                    name: {"type": "choice", "choice": choice, "confidence": 0.9}
                    for name, choice in choices.items()
                }
            },
            "estimated_usd": 0.01,
        }

    calls = []

    class Decider:
        provider = "openai-decisions"
        model = "fixture"

        def assess(self, original, attempt, directory):
            calls.append("assessment")
            return response(
                completeness="complete", reviewability="sufficient", repair="none"
            )

        def compare(self, original, incumbent, candidate, directory):
            calls.append("comparison")
            return response(comparison=outcome)

    monkeypatch.setattr(
        "vipi.ocr.recovery.selection.route_extended", lambda *args: {"route": "inspect"}
    )
    store = RunStore(tmp_path / "runs", "ppocr-v6-tiny")
    result = recovery_pipeline.extract(
        source, "ppocr-v6-tiny", engine=Engine(), decider=Decider(), store=store
    )

    assert result["text"] == expected_text
    assert result["selection"]["ocr_incomplete"] is False
    assert calls == expected_calls
    assert result["cost"]["selection_api_calls"] == len(expected_calls)
    assert [step["view_id"] for step in result["variants"][1:]] == [
        "bicubic-2x",
        "lanczos-1.5x",
    ]
    comparisons = [
        decision
        for decision in result["selection"]["decisions"]
        if decision["kind"] == "upscale_comparison"
    ]
    if "comparison" in expected_calls:
        assert len(comparisons) == 1 and comparisons[0]["comparison"] == outcome
    else:
        assert not comparisons
        attempts = json.loads((store.directory / "attempts.json").read_text())
        assert attempts[1]["review"] == result["variants"][1]["review"] == {
            "comparison": "skipped_retention",
            "incumbent": "0001",
            "lost_confident_tokens": ["keep"],
        }


@pytest.mark.parametrize("window", [None, 4])
def test_chunked_local_attention_retains_the_full_causal_context(window):
    import torch
    from vipi.local_attention import causal_attention

    torch.manual_seed(17)
    q = torch.randn(1, 4, 11, 8)
    k, v = torch.randn(1, 2, 11, 8), torch.randn(1, 2, 11, 8)
    positions = torch.arange(11)
    allowed = positions[None, :] <= positions[:, None]
    if window is not None:
        allowed &= positions[None, :] > positions[:, None] - window
    expected = torch.nn.functional.scaled_dot_product_attention(
        q,
        k.repeat_interleave(2, dim=1),
        v.repeat_interleave(2, dim=1),
        attn_mask=allowed,
        scale=0.25,
    )
    actual = causal_attention(q, k, v, window, 0.25, query_chunk=3)
    torch.testing.assert_close(actual, expected, rtol=1e-5, atol=1e-6)


def test_serial_vision_preserves_every_tile_and_hidden_state():
    import torch
    from transformers import Siglip2VisionConfig, Siglip2VisionModel
    from vipi.local_attention import serial_vision_forward

    torch.manual_seed(21)
    model = Siglip2VisionModel(
        Siglip2VisionConfig(
            hidden_size=16,
            intermediate_size=32,
            num_hidden_layers=1,
            num_attention_heads=2,
            num_patches=4,
            patch_size=4,
        )
    ).eval()
    pixels = torch.randn(3, 4, 3 * 4 * 4)
    shapes = torch.tensor([[2, 2], [2, 2], [2, 2]])
    masks = torch.ones(3, 4)
    with torch.inference_mode():
        expected = model(
            pixel_values=pixels,
            spatial_shapes=shapes,
            pixel_attention_mask=masks,
            return_dict=True,
            output_hidden_states=True,
        )
        actual = serial_vision_forward(
            model.forward,
            pixels,
            shapes,
            masks,
            return_dict=True,
            output_hidden_states=True,
        )
    torch.testing.assert_close(actual.last_hidden_state, expected.last_hidden_state)
    torch.testing.assert_close(actual.pooler_output, expected.pooler_output)
    for got, want in zip(actual.hidden_states, expected.hidden_states, strict=True):
        torch.testing.assert_close(got, want)


def _require_mps():
    """Skip before any tensor or model touches the MPS device."""
    torch = pytest.importorskip("torch")
    if not torch.backends.mps.is_available():
        pytest.skip("MPS memory retention is specific to Apple silicon")
    return torch


def _mps_driver_growth(run, shapes):
    """Driver memory MPS keeps after empty_cache() across new tensor shapes."""
    import torch

    def settled():
        torch.mps.synchronize()
        torch.mps.empty_cache()
        return torch.mps.driver_allocated_memory()

    with torch.inference_mode():
        run(shapes[0])
        baseline = settled()
        for shape in shapes[1:]:
            run(shape)
        return settled() - baseline


def test_mps_language_attention_keeps_no_memory_per_request_shape():
    # Masked SDPA kept about 1.1 GiB per key length on MPS (PyTorch 2.11), so
    # a folder scan ran out of memory after about a dozen visual reviews.
    torch = _require_mps()
    from vipi.local_attention import causal_attention

    def run(length):
        q = torch.randn(1, 32, length, 64, device="mps", dtype=torch.float16)
        k = torch.randn(1, 8, length, 64, device="mps", dtype=torch.float16)
        causal_attention(q, k, torch.randn_like(k), None, 0.125)

    growth = _mps_driver_growth(run, [3000, 3100, 3200, 3300, 3400])
    assert growth < 64 * 2**20


def test_mps_eager_vision_attention_keeps_no_memory_per_tile_shape():
    # The d1 vision tower runs eager attention on MPS; its SDPA kept about
    # 0.1 GiB per patch count, and tiles have up to 1024 patches.
    torch = _require_mps()
    from transformers import Siglip2VisionConfig, Siglip2VisionModel

    model = Siglip2VisionModel(
        Siglip2VisionConfig(
            hidden_size=128,
            intermediate_size=128,
            num_hidden_layers=1,
            num_attention_heads=16,
            num_patches=1024,
            patch_size=4,
        )
    )
    model = model.to("mps", torch.float16).eval()
    model.set_attn_implementation("eager")

    def run(rows):
        patches = rows * 30
        model(
            pixel_values=torch.randn(1, patches, 48, device="mps", dtype=torch.float16),
            spatial_shapes=torch.tensor([[rows, 30]], device="mps"),
            pixel_attention_mask=torch.ones(1, patches, device="mps"),
        )

    growth = _mps_driver_growth(run, [24, 25, 26, 27, 28])
    assert growth < 64 * 2**20


def test_clef_flash_replaces_clef_as_the_pinned_quality_model():
    from vipi.config import DECISION_PROVIDERS, LOCAL_DECISION_PROVIDERS, ScanOptions
    from vipi.local_decisions import MODELS

    flash = MODELS["clef-flash"]
    assert flash["repository"] == "Cloudflare/clef-flash"
    assert len(flash["revision"]) == 40
    assert flash["runtime"] == "clef"
    assert MODELS["d1"]["runtime"] == "d1"
    assert set(MODELS) == {"clef-flash", "d1"}  # Clef was removed (ADR 0065)
    assert LOCAL_DECISION_PROVIDERS == ("clef-flash", "d1")
    assert "clef" not in DECISION_PROVIDERS
    with pytest.raises(ValueError, match="clef-flash"):
        ScanOptions(decision_provider="clef").resolved_decision_provider
    options = ScanOptions(ocr_mode="speed", decision_provider="clef-flash")
    assert options.resolved_decision_provider == "clef-flash"
    assert options.resolved_detector == "clef-flash"
    assert ScanOptions().resolved_decision_provider == "clef-flash"  # quality default
    with pytest.raises(ValueError, match="clef-flash"):
        ScanOptions(
            ocr_execution_mode="cloud", decision_provider="clef-flash"
        ).resolved_decision_provider


def test_clef_runtime_models_need_their_joint_head(tmp_path, monkeypatch):
    from vipi.local_decisions import MODELS, validate_model

    code = b"# pinned fixture\n"
    monkeypatch.setitem(
        MODELS,
        "clef-flash",
        {
            **MODELS["clef-flash"],
            "revision": "fixed",
            "code": {"joint_schema_model.py": hashlib.sha256(code).hexdigest()},
        },
    )
    (tmp_path / "READY.json").write_text(json.dumps({"revision": "fixed"}))
    (tmp_path / "joint_schema_model.py").write_bytes(code)
    for name in ("config.json", "tokenizer_config.json", "model.safetensors"):
        (tmp_path / name).write_text("{}")
    with pytest.raises(ValueError, match="joint_head.safetensors"):
        validate_model("clef-flash", tmp_path)
    (tmp_path / "joint_head.safetensors").write_bytes(b"")
    assert validate_model("clef-flash", tmp_path)["runtime"] == "clef"


def test_clef_runtime_can_load_with_a_device_map(tmp_path):
    # The pinned Clef/Clef-Flash loader (joint_schema_model.load_release_model)
    # calls from_pretrained(..., device_map={"": device}); transformers needs
    # accelerate for that, so it must ship with the detector-local extra.
    transformers = pytest.importorskip("transformers")

    config = transformers.GPT2Config(n_layer=1, n_embd=8, n_head=2, vocab_size=16)
    transformers.GPT2LMHeadModel(config).save_pretrained(tmp_path)
    model = transformers.GPT2LMHeadModel.from_pretrained(
        tmp_path, device_map={"": "cpu"}
    )
    assert str(model.device) == "cpu"
