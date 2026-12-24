"""The steps in which a model writes: after the rules' report, and never trusted."""

import pytest

from factualreport import Engine, Options
from factualreport.ai import rephrase, review
from factualreport.ai.review import ReviewResult

TEXT = "Officer Greg Hanson brutally grabbed my arm. I did not hit him. The clerk stole my wallet."


@pytest.fixture(scope="module")
def engine():
    return Engine()


@pytest.fixture
def model(monkeypatch):
    """Let `answer(sentence)` stand in for the rephrasing model."""
    def use(answer):
        monkeypatch.setattr(rephrase, "is_available", lambda: True)
        monkeypatch.setattr(rephrase, "propose", lambda segment, *ir: answer(segment.neutral_text or segment.text))
    return use


def codes(report):
    return [d.code for d in report.diagnostics]


def test_a_sentence_that_changes_the_facts_is_not_used(engine, model):
    rules = engine.run(TEXT)
    model(lambda sentence: sentence.replace("did not hit", "hit").replace("arm", "neck").replace("took", "stole"))
    report = engine.run(TEXT, Options(rephrase=True))
    assert report.text == rules.text
    assert "REPHRASE_REJECTED" in codes(report)


def test_only_the_checked_sentence_changes(engine, model):
    rules = engine.run(TEXT)
    model(lambda s: "Reporter states that the clerk took my wallet" if "clerk" in s else "")
    report = engine.run(TEXT, Options(rephrase=True))
    head, _, narrative = report.text.rpartition("Review for accuracy.")
    assert head == rules.text.rpartition("Review for accuracy.")[0], "the other sections stay"
    assert "Reporter states that the clerk took my wallet." in narrative
    assert "I did not hit him." in narrative
    assert "ORIGINAL WORDING" in head, "rephrasing used to drop this section"
    assert any(rules.text in (t.before or "") for t in report.result.trace), "the rules' version is kept"


def test_a_model_that_fails_leaves_the_report_alone(engine, model):
    def fail(sentence):
        raise RuntimeError("out of memory")

    model(fail)
    report = engine.run(TEXT, Options(rephrase=True))
    assert report.text == engine.run(TEXT).text
    assert "REPHRASE_ERROR" in codes(report)
    assert report.record.writing_models[0].outcome == "error"


def test_an_unchanged_answer_is_no_change(engine, model):
    model(lambda sentence: sentence)
    [used] = engine.run(TEXT, Options(rephrase=True)).record.writing_models
    assert used.outcome == "no_change"


def test_raw_mode_can_be_rephrased(engine, model):
    model(lambda s: "Reporter states that the clerk took my wallet." if "clerk" in s else s)
    assert engine.run(TEXT, Options(mode="raw", rephrase=True)).text.endswith("states that the clerk took my wallet.")


def test_nothing_touches_the_text_after_the_check(engine, monkeypatch):
    """A clean-up pass used to edit what the check had approved."""
    monkeypatch.setattr(review, "review_report", lambda draft, provider, model: ReviewResult(
        enabled=True, provider="ollama", verdict="ok", proposed_completion="Checked  text ,as it is"))
    monkeypatch.setattr(review, "apply_completion", lambda result, draft: result.proposed_completion)
    assert engine.run(TEXT, Options(ai_review="ollama")).text == "Checked  text ,as it is"


def test_the_notice_of_a_clean_report_is_not_the_models_business(engine, monkeypatch):
    drafts = []

    def finish(draft, provider, model):
        drafts.append(draft)
        return ReviewResult(enabled=True, provider="ollama", verdict="ok",
                            proposed_completion=draft.replace("I did not hit him.", "Reporter did not hit him."))

    monkeypatch.setattr(review, "review_report", finish)
    options = {"clean_report": True}
    rules = engine.run(TEXT, Options(**options)).text
    report = engine.run(TEXT, Options(**options, ai_review="ollama"))
    notice = rules.split("\n\n")[0]
    assert notice not in drafts[0]
    assert "Hanson" not in drafts[0]
    assert report.text.startswith(notice)
    assert "AI_FINISH_APPLIED" in codes(report), [d.message for d in report.diagnostics]


def test_the_steps_are_recorded_in_order(engine, model, monkeypatch):
    monkeypatch.setattr(review, "review_report", lambda draft, provider, model: ReviewResult())
    model(lambda sentence: sentence)
    record = engine.run(TEXT, Options(rephrase=True, ai_review="auto")).record
    assert record.steps[-2:] == ["rephrase", "ai_review"]
    assert [m.step for m in record.writing_models] == ["rephrase", "ai_review"]
    assert not {"rephrase", "ai_review", "llm_review"} & set(engine.run(TEXT).record.steps)
