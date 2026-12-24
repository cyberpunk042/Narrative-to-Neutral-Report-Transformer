"""What the narrator says did not happen must be visible, exact and theirs."""

import pytest

from ntnrt.core.context import TransformRequest
from ntnrt.core.engine import Engine
from ntnrt.output.structured import build_structured_output
from ntnrt.pipelines import setup_default_pipeline

pytestmark = pytest.mark.integration

HEADER = "DENIALS (as stated by Reporter)"


@pytest.fixture(scope="module")
def engine():
    eng = Engine()
    setup_default_pipeline(eng)
    return eng


def run(engine, text, mode="strict"):
    return engine.transform(TransformRequest(text=text, metadata={"selection_mode": mode}), "default")


def denials(report: str) -> dict[str, list[str]]:
    """The section as {group: [sentence]}."""
    groups: dict[str, list[str]] = {}
    if HEADER not in report:
        return groups
    current = None
    for line in report.split(HEADER, 1)[1].splitlines()[2:]:
        if line.startswith("  ABOUT "):
            current = line.strip().rstrip(":")
            groups[current] = []
        elif line.startswith("    • ") and current:
            groups[current].append(line[6:])
        elif line and not line.startswith("ℹ️"):
            break
    return groups


@pytest.mark.parametrize("text", [
    "I did not hit Officer Smith.",
    "I never resisted.",
    "I wasn't drunk.",
    "I had no weapon.",
    "I did not hit or push him.",
    "I did not assault Officer Smith.",
    "I denied hitting him.",
    "I swear I did not touch him.",
    "I am sure I never touched him.",
    "I told the officer I did not consent.",
    # Shortening these would change what they say
    "I did not hit him until he hit me.",
    "I did not run but Officer Smith tackled me.",
])
def test_own_denials_are_shown_whole(engine, text):
    assert denials(run(engine, text).rendered_text) == {"ABOUT REPORTER": [text]}


@pytest.mark.parametrize("text", [
    "Officer Smith never told me why I was stopped.",
    "No one read me my rights.",
    "He grabbed me and didn't let go.",
])
def test_denials_about_others_are_separate(engine, text):
    assert denials(run(engine, text).rendered_text) == {"ABOUT OTHERS": [text]}


@pytest.mark.parametrize("text", [
    "I hit Officer Smith.",
    "Officer Smith said I did not cooperate.",
    "He said he did not hit me.",
    "Officer Smith denied that he hit me.",
    'He said "I did not touch you."',
    'Officer Smith said "Stop there. I did not touch you. Go home."',
    "He told me not to move.",
    "If I did not comply, he would hit me.",
    "Did I not cooperate?",
    "I think I did not hit him.",
    "They were not brutal.",
])
def test_what_is_not_the_narrators_denial(engine, text):
    assert HEADER not in run(engine, text).rendered_text


@pytest.mark.parametrize("mode", ["strict", "full", "timeline", "events", "recompose"])
def test_denials_are_shown_in_every_mode(engine, mode):
    report = run(engine, "I did not hit Officer Smith.", mode).rendered_text
    assert denials(report) == {"ABOUT REPORTER": ["I did not hit Officer Smith."]}


def test_a_shown_denial_is_not_also_an_error(engine):
    report = run(engine, "I did not hit Officer Smith.").rendered_text
    assert "not_asserted_denied" not in report
    assert "Not Asserted Denied" not in report


def test_denial_is_in_the_json(engine):
    text = "I did not hit Officer Smith. Officer Smith said I did not cooperate."
    output = build_structured_output(run(engine, text), text)
    assert [s.text for s in output.atomic_statements if s.denial == "reporter"] == ["I did not hit Officer Smith."]
