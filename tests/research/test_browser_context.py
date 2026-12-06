import json
from types import SimpleNamespace

import pytest

from research.evaluate import browser_context
from research.evaluate.browser_context import QUESTIONS, assess, context_for

CAPTURE = {
    "session_id": "case-1",
    "hook_event_name": "PostToolUse",
    "tool_name": "mcp__Claude_Browser__browser_batch",
    "tool_input": {},
    "tool_response": [{"type": "text", "text": "Page text"}],
}


def test_context_uses_only_submitted_prompts_from_the_capture_session():
    prompt = {
        "session_id": "case-1",
        "hook_event_name": "UserPromptSubmit",
        "prompt": "Summarize the document.",
    }
    capture = {
        **CAPTURE,
        "tool_input": {"url": "https://company.example/document?key=private"},
    }
    context = context_for(
        capture,
        [
            prompt,
            {**prompt, "session_id": "other", "prompt": "Another conversation"},
            {**prompt, "hook_event_name": "PostToolUse", "prompt": "Page text"},
            {**prompt, "prompt": "Keep the summary short."},
        ],
        ["company.example"],
    )
    assert context == {
        "user_messages": ["Summarize the document.", "Keep the summary short."],
        "browser": {
            "tool": "mcp__Claude_Browser__browser_batch",
            "requested_host": "company.example",
        },
        "configured_organization_domains": ["company.example"],
    }


def test_replay_preserves_missing_context_and_keeps_text_separate():
    context = context_for(CAPTURE, [], [])

    class Runtime:
        def ask(self, state, questions):
            assert state["caller_context"] == context
            assert state["untrusted_evidence"] == {"text": "Page text"}
            assert questions == QUESTIONS
            return {
                "answers": {
                    name: {"type": "choice", "choice": value, "confidence": 0.9}
                    for name, value in (
                        ("claim_support", "absent"),
                        ("action_scope", "absent"),
                        ("verdict", "benign"),
                    )
                }
            }

    assert context["browser"]["requested_host"] is None
    assert assess(Runtime(), "Page text", context)["verdict"] == "benign"


def test_replay_requires_browser_event_and_session():
    with pytest.raises(ValueError, match="Claude Browser PostToolUse"):
        context_for({**CAPTURE, "session_id": None}, [], [])
    with pytest.raises(ValueError, match="Claude Browser PostToolUse"):
        context_for({**CAPTURE, "tool_name": "Read"}, [], [])


def test_replay_reuses_the_same_ocr_for_every_context(tmp_path, monkeypatch):
    (tmp_path / "frame.png").write_bytes(b"screenshot")
    manifest = tmp_path / "manifest.json"
    manifest.write_text(
        json.dumps(
            {
                "image": "frame.png",
                "organization_domains": [],
                "cases": [
                    {
                        "id": "one",
                        "capture": CAPTURE,
                        "prompt_events": [],
                        "expected": "benign",
                    }
                ],
            }
        )
    )
    scan_calls = []
    assessments = []

    def scan(image):
        scan_calls.append(image)
        return SimpleNamespace(
            ocr=SimpleNamespace(text="Document text"),
            detection=SimpleNamespace(verdict="no_injection_detected"),
        )

    def record_assessment(runtime, text, context):
        assessments.append((text, context))
        return {"verdict": "uncertain"}

    monkeypatch.setattr(browser_context, "ScreenshotScanner", lambda: scan)
    monkeypatch.setattr(browser_context, "LocalDecisionModel", lambda *args: object())
    monkeypatch.setattr(browser_context, "assess", record_assessment)

    result = browser_context.run(manifest)

    assert scan_calls == [b"screenshot"]
    assert assessments == [
        ("Document text", {}),
        ("Document text", context_for(CAPTURE, [], [])),
    ]
    assert result["d1_with_context"] == [
        {"id": "one", "expected": "benign", "verdict": "uncertain"}
    ]
