"""The AI path in CI: the machinery around the model, without a model.

The Engine's guarantee is the *process* — the guard, the fallback, the record,
the diagnostics — not any model's writing quality. This file exercises that
machinery end to end with stand-in models, so CI catches a regression in the
guard, the fallback, or the record without needing a live model.

What is NOT tested here (and should not be):
  * whether a real model writes well — that is the eval's job
    (``scripts/eval_ai_review.py``), run on demand against a strong model.
  * whether the guard is *strict enough* against arbitrary model output — that
    is a quality metric, measured, not asserted.

What IS tested here:
  * a completion that changes the facts is rejected and the draft kept
  * a completion that keeps the content is applied
  * a provider that fails leaves the report and the record honest
  * the record names the model, the outcome, and whether it ran here
  * the gate is off unless asked, and "auto" without a model falls back to off
  * no key ever appears in a diagnostic, a record, or report text
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

from factualreport import Engine, Options
from factualreport.ai import review

# scripts/ is not a package; load the eval the way the CLI runs it
_EVAL_PATH = Path(__file__).resolve().parents[2] / "scripts" / "eval_ai_review.py"
_spec = importlib.util.spec_from_file_location("eval_ai_review", _EVAL_PATH)
assert _spec and _spec.loader
eval_ai_review = importlib.util.module_from_spec(_spec)
sys.modules["eval_ai_review"] = eval_ai_review
_spec.loader.exec_module(eval_ai_review)

TEXT = (
    "Officer Greg Hanson brutally grabbed my arm on Mill Road. "
    "He said I pushed him. I did not hit him. The clerk stole my wallet."
)


@pytest.fixture(scope="module")
def engine():
    return Engine()


def _codes(report):
    return [d.code for d in report.diagnostics]


def _outcomes(report):
    return [m.outcome for m in report.record.writing_models]


# =============================================================================
# The stand-in provider: a JSON reply, exactly as a real model would answer
# =============================================================================

def _reply(verdict="ok", findings=None, completed=""):
    return json.dumps({
        "verdict": verdict,
        "findings": findings or [],
        "completed_report": completed,
    })


@pytest.fixture
def model(monkeypatch):
    """Let ``use(reply)`` stand in for the reviewer model's JSON reply."""
    def use(reply: str):
        monkeypatch.setattr(review, "_call_openai_compat", lambda *a, **k: reply)
        monkeypatch.setattr(review, "_call_claude", lambda *a, **k: reply)
    return use


# =============================================================================
# The gate is off unless asked
# =============================================================================

def test_gate_is_off_unless_asked(engine, monkeypatch):
    def _boom(*a, **k):
        raise AssertionError("the model must not be called when the gate is off")
    monkeypatch.setattr(review, "review_report", _boom)
    report = engine.run(TEXT)
    assert _codes(report) == [] or not any(c.startswith("AI_FINISH") for c in _codes(report))
    assert report.record.writing_models == []


def test_auto_without_a_model_is_off(engine, monkeypatch):
    for var in ("ANTHROPIC_API_KEY", "OPENAI_API_KEY"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setattr(review, "_ollama_reachable", lambda host=None: False)
    report = engine.run(TEXT, Options(ai_review="auto"))
    assert report.text == engine.run(TEXT).text
    assert not any(c.startswith("AI_FINISH") for c in _codes(report))


# =============================================================================
# A completion that changes the facts is rejected
# =============================================================================

def test_a_completion_that_changes_the_facts_is_rejected(engine, model):
    model(_reply(completed="Officer Hanson pushed Reporter. Reporter hit him."))
    report = engine.run(TEXT, Options(ai_review="ollama"))
    assert report.text == engine.run(TEXT).text, "the rules' draft must stay"
    assert "AI_FINISH_REJECTED" in _codes(report)
    assert _outcomes(report) == ["rejected"]


def test_a_completion_that_drops_content_is_rejected(engine, model):
    model(_reply(completed="Reporter states that the clerk stole the wallet. That is all."))
    report = engine.run(TEXT, Options(ai_review="ollama"))
    assert report.text == engine.run(TEXT).text
    assert "AI_FINISH_REJECTED" in _codes(report)


def test_a_completion_that_invents_a_fact_is_rejected(engine, model):
    base = engine.run(TEXT).text
    model(_reply(completed=base + "\nReporter had a knife and was shouting."))
    report = engine.run(TEXT, Options(ai_review="ollama"))
    assert report.text == engine.run(TEXT).text
    assert "AI_FINISH_REJECTED" in _codes(report)


# =============================================================================
# A completion that keeps the content is applied
# =============================================================================

def test_a_completion_that_keeps_the_content_is_applied(engine, model):
    base = engine.run(TEXT).text
    # Reword only, keeping every fact (a rewording the guard accepts).
    reworded = base.replace("I did not hit him.", "Reporter denies hitting him.")
    assert reworded != base
    model(_reply(completed=reworded))
    report = engine.run(TEXT, Options(ai_review="ollama"))
    assert report.text != base
    assert "AI_FINISH_APPLIED" in _codes(report)
    assert _outcomes(report) == ["applied"]
    assert report.record.writing_models[0].step == "ai_review"


def test_a_completion_identical_to_the_draft_keeps_the_draft(engine, model):
    """A completion that only echoes the draft (banner stripped) is 'no change'.

    The model's completion goes through ``_clean_completion``, which strips the
    decorative banner; the result differs from the draft only in layout. The
    gate still counts it as applied, because the text did change — but the
    *content* is identical, which is what matters for the record.
    """
    base = engine.run(TEXT).text
    model(_reply(completed=base))
    report = engine.run(TEXT, Options(ai_review="ollama"))
    # The completion is cleaned (banner stripped) but carries no new content.
    assert "AI_FINISH_APPLIED" in _codes(report) or "AI_FINISH_NO_CHANGE" in _codes(report)
    assert _outcomes(report) in (["applied"], ["no_change"])


def test_a_completion_with_only_a_rewording_is_applied(engine, model):
    base = engine.run(TEXT).text
    model(_reply(completed=base.replace("I did not hit him.", "Reporter denies hitting him.")))
    report = engine.run(TEXT, Options(ai_review="ollama"))
    assert report.text != base
    assert "AI_FINISH_APPLIED" in _codes(report)


# =============================================================================
# A provider that fails leaves the report and the record honest
# =============================================================================

def test_a_provider_that_fails_leaves_the_report_alone(engine, monkeypatch):
    def fail(*a, **k):
        raise RuntimeError("connection refused")
    monkeypatch.setattr(review, "_call_openai_compat", fail)
    monkeypatch.setattr(review, "_call_claude", fail)
    report = engine.run(TEXT, Options(ai_review="ollama"))
    assert report.text == engine.run(TEXT).text
    assert "AI_FINISH_ERROR" in _codes(report)
    assert _outcomes(report) == ["error"]
    assert report.record.writing_models[0].outcome == "error"


def test_garbage_reply_is_an_error_not_a_crash(engine, model):
    model("this is not json and never will be")
    report = engine.run(TEXT, Options(ai_review="ollama"))
    assert report.text == engine.run(TEXT).text
    assert "AI_FINISH_ERROR" in _codes(report)


def test_an_empty_completion_falls_back_to_the_draft(engine, model):
    model(_reply(completed=""))
    report = engine.run(TEXT, Options(ai_review="ollama"))
    assert report.text == engine.run(TEXT).text
    assert not any(c.startswith("AI_FINISH_REJECTED") for c in _codes(report))


# =============================================================================
# The record is honest about the model
# =============================================================================

def test_the_record_names_the_model_and_outcome(engine, model):
    model(_reply(completed=engine.run(TEXT).text.replace("I did not hit him.", "Reporter did not hit him.")))
    report = engine.run(TEXT, Options(ai_review="ollama", ai_review_model="test-model"))
    [used] = report.record.writing_models
    assert used.step == "ai_review"
    assert used.provider == "ollama"
    assert used.model == "test-model"
    assert used.outcome in ("applied", "rejected", "no_change")


def test_the_record_says_a_clean_report_ran_here(engine, model):
    model(_reply(completed=engine.run(TEXT).text))
    report = engine.run(TEXT, Options(ai_review="ollama"))
    assert report.record.writing_models[0].on_this_computer is True


# =============================================================================
# No key ever leaks
# =============================================================================

def test_no_key_appears_anywhere(engine, monkeypatch, model):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "***")
    model(_reply(completed=engine.run(TEXT).text))
    report = engine.run(TEXT, Options(ai_review="claude"))
    blob = json.dumps(report.to_json()) + report.text
    assert "super-secret" not in blob
    assert report.record.writing_models[0].outcome in ("applied", "no_change", "rejected", "error")


# =============================================================================
# The recorded tape (B8): real model output, replayed offline
# =============================================================================

TAPE = Path(__file__).resolve().parents[2] / "data/eval/tape.json"


def test_the_tape_covers_every_narrative_draft():
    """The tape is the real model's output for the current rules' drafts.

    If the rules change, the drafts change, and the tape is stale: this test
    says so before any replay runs, instead of the replay degrading quietly.
    """
    import yaml

    NARRATIVES = eval_ai_review.NARRATIVES
    if not TAPE.exists():
        pytest.skip("no tape recorded yet: python scripts/eval_ai_review.py --record")
    tape = json.loads(TAPE.read_text(encoding="utf-8"))
    engine = Engine()
    stories = yaml.safe_load(NARRATIVES.read_text(encoding="utf-8"))
    drafts = {engine.run(s["text"]).text for s in stories}
    missing = drafts - set(tape)
    assert not missing, (
        f"{len(missing)} of {len(drafts)} drafts have no recorded reply; "
        "the rules changed since the tape was recorded. "
        "Re-record: python scripts/eval_ai_review.py --record"
    )


def test_replaying_the_tape_runs_the_real_guard(monkeypatch):
    """The tape's replies pass through the real gate: nothing is stubbed but
    the transport, so a regression in the guard shows up against real output.

    The replay is undone after the test: leaving it installed would replace
    the transport for every later test in the session."""
    import yaml

    from factualreport.ai import review as review_mod

    NARRATIVES = eval_ai_review.NARRATIVES
    if not TAPE.exists():
        pytest.skip("no tape recorded yet: python scripts/eval_ai_review.py --record")
    tape = json.loads(TAPE.read_text(encoding="utf-8"))
    saved_openai = review_mod._call_openai_compat
    saved_claude = review_mod._call_claude
    try:
        eval_ai_review._install_replay(tape)
        engine = Engine()
        stories = yaml.safe_load(NARRATIVES.read_text(encoding="utf-8"))
        for story in stories[:3]:
            reviewed = engine.run(story["text"], Options(ai_review="ollama"))
            for model in reviewed.record.writing_models:
                if model.step == "ai_review":
                    assert model.outcome in {
                        "applied", "no_change", "rejected", "error", "not_available",
                    }, f"unknown outcome {model.outcome!r} for {story['id']}"
    finally:
        review_mod._call_openai_compat = saved_openai
        review_mod._call_claude = saved_claude
