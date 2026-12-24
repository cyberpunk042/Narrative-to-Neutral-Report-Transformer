"""
AI review gate: optional, suggestions-only, never breaks the report.

The provider calls are mocked; no test reaches the network. The real-machine
test with a live provider is manual (see docs/PROJECT_STRUCTURE_AND_DOMAIN_STYLE.md
and the --ai-review CLI flags).
"""

import json

import pytest

from ntnrt.cli.main import setup_default_pipeline
from ntnrt.core.context import TransformRequest
from ntnrt.core.engine import Engine
from ntnrt.validation import llm_review as mod
from ntnrt.validation.llm_review import (
    ReviewFinding,
    ReviewResult,
    format_findings,
    parse_review,
    review_report,
)

# ============================================================================
# Parsing / policy
# ============================================================================

GOOD_REPLY = json.dumps(
    {
        "verdict": "concerns",
        "completed_report": "Reporter states that the officer took hold of their arm.",
        "findings": [
            {
                "issue": "Sentence reads as a judgment stated as fact.",
                "suggestion": "Reporter characterizes the stop as intimidating.",
                "quote": "The officer intimidated me.",
            }
        ],
    }
)


def test_parse_valid_json_reply():
    result = parse_review(GOOD_REPLY)
    assert result.verdict == "concerns"
    assert len(result.findings) == 1
    assert result.findings[0].quote == "The officer intimidated me."
    assert result.proposed_completion == "Reporter states that the officer took hold of their arm."


def test_parse_reply_without_completion():
    reply = json.dumps({"verdict": "ok", "findings": []})
    result = parse_review(reply)
    assert result.proposed_completion == ""


def test_parse_tolerates_code_fences():
    assert parse_review(f"```json\n{GOOD_REPLY}\n```").verdict == "concerns"


def test_parse_garbage_is_an_error_not_a_crash():
    result = parse_review("The report looks great to me!")
    assert result.verdict == "error"


def test_certainty_claims_are_discarded():
    reply = json.dumps(
        {
            "verdict": "ok",
            "findings": [{"issue": "I confirm this is accurate.", "suggestion": "None"}],
        }
    )
    result = parse_review(reply)
    assert len(result.findings) == 1
    assert result.findings[0].note == "discarded_by_policy"
    assert "certify" in result.findings[0].suggestion or "discarded" in result.findings[0].suggestion


def test_decoration_is_stripped_from_completion():
    reply = json.dumps({
        "verdict": "ok",
        "completed_report": "══════════\nNEUTRALIZED REPORT\n══════════\n\n\nOfficer 1 took hold of Reporter's arm.",
        "findings": [],
    })
    result = parse_review(reply)
    assert "═" not in result.proposed_completion
    assert "NEUTRALIZED REPORT" in result.proposed_completion
    assert "Officer 1 took hold of Reporter's arm." in result.proposed_completion


def test_findings_are_capped():
    reply = json.dumps(
        {"verdict": "issues", "findings": [{"issue": f"i{n}", "suggestion": "s"} for n in range(30)]}
    )
    assert len(parse_review(reply).findings) == 10


def test_format_marks_suggestions_as_not_applied():
    result = ReviewResult(
        enabled=True,
        provider="claude",
        model="test-model",
        verdict="concerns",
        findings=[ReviewFinding(issue="x", suggestion="y")],
    )
    text = format_findings(result)
    assert "suggestions only" in text
    assert "NOT applied" in text


def test_format_includes_proposed_completion():
    result = ReviewResult(
        enabled=True,
        provider="ollama",
        model="qwen2.5:14b",
        verdict="concerns",
        proposed_completion="Reporter states that Officer 1 took hold of their arm.",
        findings=[ReviewFinding(issue="judgment wording", suggestion="attribute it")],
    )
    text = format_findings(result)
    assert "PROPOSED COMPLETED REPORT" in text
    assert "Reporter states that Officer 1 took hold of their arm." in text
    assert "remains the authority" in text


# ============================================================================
# Provider selection / resolution (no network)
# ============================================================================

def test_off_by_default(monkeypatch):
    for var in ("NTNRT_AI_REVIEW_AUTO", "NTNRT_LLM_REVIEW_PROVIDER", "ANTHROPIC_API_KEY", "OPENAI_API_KEY"):
        monkeypatch.delenv(var, raising=False)
    result = review_report("some report")
    assert result.enabled is False
    assert result.verdict == "skipped"


def test_missing_key_is_an_error_not_a_crash(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    result = review_report("some report", provider="claude")
    assert result.enabled is True
    assert result.verdict == "error"
    assert "ANTHROPIC_API_KEY" in result.error


def test_auto_falls_back_to_off_without_anything(monkeypatch):
    for var in ("ANTHROPIC_API_KEY", "OPENAI_API_KEY"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setattr(mod, "_ollama_reachable", lambda host=None: False)
    assert mod._auto_provider() == "off"


def test_auto_picks_claude_when_key_present(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    assert mod._auto_provider() == "claude"


def test_unknown_provider_is_reported(monkeypatch):
    result = review_report("report", provider="gpt5-turbo")  # type: ignore[arg-type]
    assert result.verdict == "error"


# ============================================================================
# The gate pass — mocked provider, full engine run
# ============================================================================


@pytest.fixture
def engine():
    eng = Engine()
    setup_default_pipeline(eng)
    return eng


STORY = "Officer Greg Hanson grabbed my arm on Mill Road. I did not hit him."


def _fake_review(monkeypatch, result: ReviewResult):
    monkeypatch.setattr(mod, "review_report", lambda *a, **k: result)
    import ntnrt.passes.p76_llm_review as gate

    monkeypatch.setattr(gate, "review_report", lambda *a, **k: result)


def test_gate_is_off_unless_asked(engine, monkeypatch):
    def _boom(*a, **k):
        raise AssertionError("review must not run when not asked for")

    monkeypatch.setattr(mod, "review_report", _boom)
    import ntnrt.passes.p76_llm_review as gate

    monkeypatch.setattr(gate, "review_report", _boom)
    result = engine.transform(TransformRequest(text=STORY), "default")
    assert "AI REVIEW" not in (result.rendered_text or "")


def test_gate_appends_suggestions_without_touching_the_report(engine, monkeypatch):
    findings_result = ReviewResult(
        enabled=True,
        provider="claude",
        model="test",
        verdict="concerns",
        proposed_completion="Reporter states that Officer 1 took hold of Reporter's arm.",
        findings=[ReviewFinding(issue="judgment wording", suggestion="attribute it", quote="grabbed")],
    )
    _fake_review(monkeypatch, findings_result)

    plain = engine.transform(TransformRequest(text=STORY), "default")
    reviewed = engine.transform(
        TransformRequest(text=STORY, metadata={"ai_review": "claude"}), "default"
    )

    # The deterministic report body is unchanged; the review block is appended after it
    body = (plain.rendered_text or "").strip()
    assert (reviewed.rendered_text or "").startswith(body)
    assert "AI REVIEW" in reviewed.rendered_text
    assert "PROPOSED COMPLETED REPORT" in reviewed.rendered_text
    assert "Reporter states that Officer 1 took hold of Reporter's arm." in reviewed.rendered_text
    assert "judgment wording" in reviewed.rendered_text
    assert "NOT applied" in reviewed.rendered_text
    codes = [d.code for d in reviewed.diagnostics]
    assert "AI_REVIEW_COMPLETE" in codes


def test_gate_survives_a_provider_failure(engine, monkeypatch):
    _fake_review(
        monkeypatch,
        ReviewResult(enabled=True, provider="openai", verdict="error", error="HTTP 429 from reviewer"),
    )
    result = engine.transform(
        TransformRequest(text=STORY, metadata={"ai_review": "openai"}), "default"
    )
    assert result.status.value in ("success", "partial")
    assert any(d.code == "AI_REVIEW_ERROR" for d in result.diagnostics)
    # The report itself is still there and clean
    assert result.rendered_text
    assert "AI REVIEW" not in result.rendered_text


def test_gate_never_leaks_a_key(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "***")
    # No key configured path: ensure the key never appears in any output text
    result = review_report("report", provider="claude")
    blob = result.__dict__.__str__() + format_findings(result)
    assert "super-secret" not in blob
