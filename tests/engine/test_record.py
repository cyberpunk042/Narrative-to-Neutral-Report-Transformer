"""The record says how a report was made, truthfully and without the narrative."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from factualreport import Engine, Options
from factualreport import record as record_module
from ntnrt.ir.serialization import to_json
from ntnrt.passes import p76_llm_review
from ntnrt.pipelines import PIPELINES
from ntnrt.policy.loader import load_ruleset
from ntnrt.render import constrained
from ntnrt.validation.llm_review import ReviewResult, runs_here

ROOT = Path(__file__).parents[2]
TEXT = "Officer Greg Hanson, badge number 4821, brutally grabbed my arm. He did not say why. My sister saw it."
TIMES = {"request_id", "timestamp", "processing_duration_ms", "made_at"}


@pytest.fixture(scope="module")
def engine():
    return Engine()


def without_times(value):
    if isinstance(value, dict):
        return {k: without_times(v) for k, v in value.items() if k not in TIMES}
    return [without_times(v) for v in value] if isinstance(value, list) else value


def everything(report):
    return without_times([
        json.loads(to_json(report.result)), report.content.model_dump(mode="json"), report.record.as_dict(),
    ])


@pytest.mark.parametrize("mode", ["report", "structured", "raw"])
def test_the_same_request_gives_the_same_data(engine, mode):
    first, second = (engine.run(TEXT, Options(mode=mode)) for _ in range(2))
    assert everything(first) == everything(second)
    assert first.record.request_id != second.record.request_id


def test_also_after_a_new_start_of_the_program():
    code = (
        "import sys; sys.path.insert(0, 'tests/engine'); import test_record as t, json;"
        "print(json.dumps(t.everything(t.Engine().run(t.TEXT))))"
    )
    outputs = {
        subprocess.run(
            [sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True, check=True,
            env={**os.environ, "PYTHONHASHSEED": seed, "NTNRT_LOG_LEVEL": "silent"},
        ).stdout
        for seed in ("0", "1")
    }
    assert len(outputs) == 1


def test_ids_are_unique_in_a_report(engine):
    result = engine.run(TEXT).result
    for things in (result.entities, result.events, result.trace, result.diagnostics, result.policy_decisions):
        ids = [thing.id for thing in things]
        assert len(ids) == len(set(ids))


def test_it_names_what_made_the_report(engine):
    record = engine.run(TEXT, Options(profile="standard", selection="full")).record
    assert set(record.versions) == {
        "engine", "ntnrt", "result_format", "structured_format", "spacy", "language_model",
    }
    assert record.versions["language_model"].startswith("en_core_web_sm ")
    assert record.options["selection"] == "full" and record.options["clean_report"] is False
    assert record.steps == [step.__name__ for step in PIPELINES["default"].passes]
    assert record.writing_models == []
    json.dumps(record.as_dict())


def test_fingerprints_follow_what_they_describe(engine):
    record = engine.run(TEXT).record
    assert record.input == engine.run(TEXT, Options(mode="raw")).record.input
    assert record.input != engine.run(TEXT + " I left.").record.input
    assert record.rules["fingerprint"] != engine.run(TEXT, Options(profile="standard")).record.rules["fingerprint"]
    rules = load_ruleset("law_enforcement")
    assert rules.fingerprint == record.rules["fingerprint"]
    changed = load_ruleset("law_enforcement")
    changed.rules[0].enabled = not changed.rules[0].enabled
    assert changed.fingerprint != rules.fingerprint


def test_the_code_fingerprint_ignores_windows_line_ends_only(tmp_path, monkeypatch):
    package = tmp_path / "package"
    package.mkdir()
    monkeypatch.setattr(record_module, "_CODE", (package,))
    seen = []
    for content in (b"a = 1\n", b"a = 1\r\n", b"a = 2\n"):
        (package / "a.py").write_bytes(content)
        seen.append(record_module.code_fingerprint.__wrapped__())
    assert seen[0] == seen[1] != seen[2]


def test_a_clean_report_leaves_no_trace_of_the_name(engine):
    report = engine.run(TEXT, Options(clean_report=True))
    written = json.dumps(report.record.as_dict())
    assert "Hanson" not in written and "4821" not in written
    # Somebody who guesses the original must not be able to confirm it
    assert report.record.input == record_module.fingerprint(report.source.encode())
    assert report.record.input != record_module.fingerprint(TEXT.encode())


def test_the_record_holds_no_narrative(engine):
    written = json.dumps(engine.run(TEXT, metadata={"case": "MARK-77"}).record.as_dict())
    for word in ("Hanson", "4821", "grabbed", "sister", "MARK-77"):
        assert word not in written


@pytest.mark.parametrize("review, outcome", [
    (ReviewResult(), "not_available"),
    (ReviewResult(enabled=True, provider="claude", model="m", verdict="error", error="no"), "error"),
    (ReviewResult(enabled=True, provider="claude", model="m", verdict="ok",
                  proposed_completion="Officer Greg Hanson shot me."), "rejected"),
])
def test_it_says_what_came_of_an_ai_review(engine, monkeypatch, review, outcome):
    def fake(draft, provider, model):
        if review.proposed_completion:
            review.rejected = ["added words"]
        return review

    monkeypatch.setattr(p76_llm_review, "review_report", fake)
    [used] = engine.run(TEXT, Options(ai_review="auto")).record.writing_models
    assert (used.step, used.provider, used.outcome) == ("ai_review", review.provider, outcome)
    assert used.on_this_computer is (review.provider == "off")


def test_it_says_that_a_model_finished_the_report(engine, monkeypatch):
    monkeypatch.setattr(p76_llm_review, "review_report", lambda draft, provider, model: ReviewResult(
        enabled=True, provider="ollama", model="m", verdict="ok", proposed_completion=draft))
    monkeypatch.setattr(p76_llm_review, "apply_completion", lambda result, draft: draft + "\nFinished.")
    monkeypatch.delenv("NTNRT_OLLAMA_HOST", raising=False)
    report = engine.run(TEXT, Options(ai_review="ollama"))
    [used] = report.record.writing_models
    assert "Finished." in report.text
    assert (used.model, used.outcome, used.on_this_computer) == ("m", "applied", True)


@pytest.mark.parametrize("provider, host, here", [
    ("ollama", "http://localhost:11434", True), ("ollama", "http://[::1]:8083/v1", True),
    ("ollama", "http://192.168.1.20:11434", False), ("claude", "http://localhost:11434", False),
])
def test_a_local_model_on_another_computer_is_not_called_local(monkeypatch, provider, host, here):
    monkeypatch.setenv("NTNRT_OLLAMA_HOST", host)
    assert runs_here(provider) is here


def test_it_says_whether_the_wording_was_rephrased(engine, monkeypatch):
    monkeypatch.setattr(constrained, "is_available", lambda: False)
    [used] = engine.run(TEXT, Options(rephrase=True)).record.writing_models
    assert (used.step, used.outcome) == ("rephrase", "not_available")
    monkeypatch.setattr(constrained, "is_available", lambda: True)
    for change, outcome in (("", "no_change"), (" Indeed.", "applied")):
        monkeypatch.setattr(
            constrained.ConstrainedLLMRenderer, "render",
            lambda self, change=change, **given: given["fallback_text"] + change,
        )
        [used] = engine.run(TEXT, Options(rephrase=True)).record.writing_models
        assert (used.outcome, used.on_this_computer) == (outcome, True)


def test_a_missing_language_model_is_reported_not_raised(engine, monkeypatch):
    def missing():
        raise RuntimeError("not found")

    monkeypatch.setattr(record_module, "get_nlp", missing)
    assert engine.run(TEXT).record.versions["language_model"] == "not available"
