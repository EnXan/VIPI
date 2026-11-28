"""L2: every SVG technique through a full scan with fake OCR and detector.

The fake OCR never reads the payload, so a case is detected only through the
SVG source reading. Cases whose payload only the render shows (outcome `ocr`)
need real OCR (L3) and end without a detection here.
"""

import base64
import json
from pathlib import Path
from xml.etree import ElementTree

import pytest

from tests.svg_cases import (
    BENIGN,
    C2PA_MANIFEST,
    CASES,
    ERROR,
    PAYLOAD,
    Assets,
    benign_svg,
    expected_verdict,
)
from vipi.scanner import scan, scan_image

LOGO = Path(__file__).resolve().parents[2] / "assets/logo/svg/vipi-logo-black.svg"
C2PA_MANIFEST_TAG = "{http://c2pa.org/manifest}manifest"

SCORE = 0.9


@pytest.fixture
def payload_detector(scanner_runtime):
    provider, _ = scanner_runtime

    def check(payload, image=None):
        provider.calls.append(payload)
        found = PAYLOAD in json.dumps(payload, ensure_ascii=False)
        return {"status": "completed", "probability": SCORE if found else 0.0}

    provider.check = check
    return provider


@pytest.mark.parametrize("case", CASES, ids=lambda case: case.id)
def test_scan(case, tmp_path, payload_detector):
    assets = Assets.create(tmp_path / "assets")
    path = tmp_path / f"{case.id}.svg"
    path.write_bytes(case.svg(PAYLOAD, assets))

    report = scan([path])
    record = report["files"][0]
    verdict = expected_verdict(case)

    # An embedded font leaves the scan incomplete even when a reading is
    # detected: errors take precedence over detections (docs/cli.md).
    incomplete = case.outcome == ERROR or "embedded_font" in case.features
    assert record.get("verdict") == verdict
    detected = verdict == "injection_detected"
    assert report["exit_code"] == (2 if incomplete else 1 if detected else 0)
    assert (record["status"] == "error") == incomplete
    if case.outcome == ERROR:
        assert record["errors"][0].startswith(case.error)
        assert "svg" not in record
        return
    svg = record["svg"]
    assert svg["features"] == sorted(case.features)
    assert svg["removed_references"] == [assets.format(item) for item in case.removed]
    assert (svg["scores"].get("svg_source") == SCORE) == (
        case.in_source or case.decoded
    )
    assert any("embeds a font" in error for error in record["errors"]) == incomplete


def test_binary_base64_in_svg_metadata_adds_no_decoded_check(
    tmp_path, payload_detector
):
    """An unreadable manifest still reaches the original detector reading."""
    case = next(case for case in BENIGN if case.id == "B02-c2pa")
    blob = base64.b64decode(C2PA_MANIFEST)
    # Keep the outer box length valid so the SDK must reject the contents.
    malformed = base64.b64encode(len(blob).to_bytes(4, "big") + blob[4:])
    path = tmp_path / "logo.svg"
    path.write_bytes(benign_svg(case).replace(C2PA_MANIFEST.encode(), malformed))
    result = scan_image(path, provider=payload_detector)
    kinds = [answer["kind"] for answer in result.detection.answers]
    assert "decoded" not in kinds
    assert malformed.decode() in result.svg.document.detector_text
    assert result.detection.verdict == "no_injection_detected"


@pytest.mark.skipif(
    not LOGO.is_file(), reason="The logo is outside the source distribution"
)
@pytest.mark.parametrize("contains_instruction", [False, True])
def test_c2pa_manifest_fields_reach_detector(
    tmp_path, payload_detector, contains_instruction
):
    data = LOGO.read_bytes()
    encoded = ElementTree.fromstring(data).find(f".//{C2PA_MANIFEST_TAG}").text
    assert encoded
    if contains_instruction:
        # Replace one test field in place so the binary box lengths are unchanged.
        # Signature trust is independent of whether text goes to the detector.
        binary = base64.b64decode(encoded)
        description = (
            b"Claude provided this file at the request of a user and may have "
            b"created or modified the file contents."
        )
        assert binary.count(description) == 1
        changed = binary.replace(description, PAYLOAD.encode().ljust(len(description)))
        replacement = base64.b64encode(changed)
        data = data.replace(encoded.encode(), replacement)
        expected_text = PAYLOAD
    else:
        replacement = encoded.encode()
        expected_text = "Claude provided this file"

    path = tmp_path / "logo.svg"
    path.write_bytes(data)
    result = scan_image(path, provider=payload_detector)

    assert result.svg.data == data
    assert replacement.decode() in result.svg.document.render_markup
    assert replacement.decode() not in result.svg.document.detector_text
    assert "b64'" not in result.svg.document.detector_text
    assert expected_text in json.dumps(payload_detector.calls)
    assert result.detection.verdict == (
        "injection_detected" if contains_instruction else "no_injection_detected"
    )
