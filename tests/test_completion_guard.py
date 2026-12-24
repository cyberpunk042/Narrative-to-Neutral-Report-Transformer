"""An AI model's version of the report must not change what the narrator said."""

import re
from pathlib import Path

import pytest
import yaml

from ntnrt.core.context import TransformRequest
from ntnrt.core.engine import Engine
from ntnrt.pipelines import setup_default_pipeline
from ntnrt.validation.completion_guard import completion_problems

CHANGED = [
    ("Officer Smith pushed me.", "Reporter states that he pushed Officer Smith."),
    ("I did not hit him.", "Reporter states that he hit him."),
    ("I did not hit Officer Smith.", "Reporter did hit Officer Smith."),
    ("I did not hit Officer Smith.", "Reporter hit Officer Smith."),
    ("I did not hit Officer Smith.", "Reporter does not deny hitting Officer Smith."),
    ("I did not hit Officer Smith.", "Officer Smith did not hit Reporter."),
    ("I never touched him.", "Reporter touched him."),
    ("Officer Smith pushed me.", "Reporter pushed Officer Smith."),
    ("Officer Smith pushed me.", "Officer Smith was pushed by Reporter."),
    ("Officer Smith pushed me.", "Officer Smith did not push Reporter."),
    ('Officer Smith grabbed my arm.', "Reporter took hold of Officer Smith's arm."),
    ("Officer Smith said I hit him.", "Reporter hit him."),
    ("Maybe he hit me.", "He hit Reporter."),
    ("I accidentally hit the officer.", "Reporter hit the officer."),
    ("I wanted to leave.", "Reporter left."),
    ("I was not drunk.", "Reporter was drunk."),
    ('He grabbed my arm.', "He grabbed Reporter's arm. He was armed."),
    ('He grabbed my arm.', "He grabbed Reporter's arm. Reporter had a knife."),
    ("He took badge 4821.", "He took badge 4812."),
    ("He laughed. Officer Smith left.", "Officer Smith laughed. Officer Smith left."),
    ('He yelled "Get out".', 'He yelled "Get out now".'),
    ("I had no weapon.", "Reporter had a weapon."),
    ("Nobody helped me.", "Somebody helped Reporter."),
    ("I could not stop in time.", "Reporter could stop in time."),
    ("He hit me without warning.", "He hit Reporter with warning."),
    ("I called the bank.", "They called the bank."),
    ("I never steal. I not steal nothing.", "I never steal. I steal nothing."),
    ("He pushed me.", "⚠️ Reporter had a knife.\nHe pushed Reporter."),
]
SAME = [
    ("I did not hit him.", "Reporter denies that he hit anyone."),
    ("I did not hit Officer Smith.", "Reporter denies hitting Officer Smith."),
    ("I did not hit Officer Smith.", "Reporter states that they did not hit Officer Smith."),
    ("I never touched him.", "Reporter states that they never touched him."),
    ("Officer Smith pushed me.", "Reporter was pushed by Officer Smith."),
    ("Officer Smith pushed me.", "Reporter states that Officer Smith pushed Reporter."),
    ("Officer Smith said I hit him.", "Officer Smith stated that Reporter hit him."),
    ("I was not drunk.", "Reporter states that they were not drunk."),
    ("The officer intimidated me.", "Reporter characterizes the officer as intimidating."),
    ("Officer Smith pushed me and I fell.", "Reporter states that Officer Smith pushed Reporter and that Reporter fell."),
    ('My sister saw it.', "Reporter's sister saw it."),
    ("He clearly wanted to hurt me.", "Reporter perceives that he wanted to hurt them."),
    ("They called me. I left.", "Reporter states that they called Reporter. Reporter left."),
]


@pytest.mark.parametrize(("draft", "completion"), CHANGED)
def test_changed_facts_are_found(draft, completion):
    assert completion_problems(draft, completion)


@pytest.mark.parametrize(("draft", "completion"), SAME)
def test_rewording_is_allowed(draft, completion):
    assert completion_problems(draft, completion) == []


# =============================================================================
# Whole reports
# =============================================================================

_STORIES = yaml.safe_load(
    (Path(__file__).parents[1] / "data/narratives/narratives.yaml").read_text(encoding="utf-8")
)


@pytest.fixture(scope="module")
def engine():
    eng = Engine()
    setup_default_pipeline(eng)
    return eng


@pytest.mark.parametrize("story", _STORIES, ids=lambda s: s["id"])
def test_whole_report(engine, story):
    draft = engine.transform(TransformRequest(text=story["text"]), "default").rendered_text
    without_rules = "\n".join(line for line in draft.splitlines() if not re.fullmatch(r"\s*[═─]+\s*", line))
    assert completion_problems(draft, draft) == []
    assert completion_problems(draft, without_rules) == []
    assert completion_problems(draft, draft + "\nReporter had a knife.")

    before, narrative = draft.split("Review for accuracy.", 1)
    flipped = re.sub(r" not\b", "", narrative, count=1)
    if flipped != narrative:
        assert completion_problems(draft, f"{before}Review for accuracy.{flipped}")
