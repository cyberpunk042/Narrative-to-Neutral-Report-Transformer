"""Accusations: state the act, attribute the judgment, change nothing else."""

import pytest

from nnrt.cli.main import setup_default_pipeline
from nnrt.core.context import TransformRequest
from nnrt.core.engine import Engine

pytestmark = pytest.mark.integration


@pytest.fixture(scope="module")
def engine():
    eng = Engine()
    setup_default_pipeline(eng)
    return eng


def report(engine, text):
    return engine.transform(TransformRequest(text=text), "default").rendered_text


def narrative(text: str) -> str:
    return text.split("Review for accuracy.", 1)[1].replace("═", "").strip()


def observed(text: str) -> list[str]:
    if "OBSERVED EVENTS" not in text:
        return []
    section = text.split("OBSERVED EVENTS", 1)[1]
    lines = []
    for line in section.splitlines()[2:]:
        if line.startswith("  • "):
            lines.append(line[4:])
        elif line and not line.startswith(("ℹ️", " ")):
            break
    return lines


@pytest.mark.parametrize(
    ("text", "neutral", "listed"),
    [
        ("He falsely accused me of theft.", "He accused me of theft.", '"falsely" → (left out)'),
        ("I was illegally searched.", "I was searched.", '"illegally" → (left out)'),
        ("They murdered my brother.", "They killed my brother.", '"murdered" → "killed"'),
        ("He stole my phone.", "He took my phone.", '"stole" → "took"'),
        ("My phone was stolen.", "My phone was taken.", '"stolen" → "taken"'),
        ("The thief ran away.", "The individual ran away.", '"thief" → "individual"'),
    ],
)
def test_replaced_words_are_listed(engine, text, neutral, listed):
    result = report(engine, text)
    assert narrative(result) == neutral
    assert f"• {listed}" in result
    assert f"Reporter's sentence: {text}" in result


@pytest.mark.parametrize(
    ("text", "neutral"),
    [
        ("The officer lied to me.", "The officer allegedly lied to me."),
        ("He sexually assaulted her.", "He allegedly sexually assaulted her."),
        ("He planted drugs in my car.", "He allegedly planted drugs in my car."),
        ("They violated my rights.", "They allegedly violated my rights."),
        ("They abused their power.", "They allegedly abused their power."),
        ("He fabricated evidence.", "He allegedly fabricated evidence."),
        ("I was raped by Officer Smith.", "I was allegedly raped by Officer Smith."),
        ("It was a story fabricated to hurt me.", "It was a story allegedly fabricated to hurt me."),
        ("He is a liar.", "He is described as a liar."),
        ("It was an illegal search.", "It was an allegedly unlawful search."),
        ("It was a false arrest.", "It was an allegedly false arrest."),
        ("He treated me unfairly.", "He treated me in a manner described as unfair."),
    ],
)
def test_accusations_are_attributed(engine, text, neutral):
    assert narrative(report(engine, text)) == neutral


@pytest.mark.parametrize(
    "text",
    [
        # Denials
        "I never attacked him.", "I never slammed him.", "He did not lie.", "He is not a liar.",
        # The narrator's own admissions
        "I lied to the officer.", "I stole the phone.", "I attacked him.", "I slammed him.",
        # Someone else's words, questions, conditions
        "He said I stole the phone.", "He said I attacked him.", "Did he lie to me?",
        "If he lied, I will sue.", "She told me they illegally searched the car.",
        # Nobody is accused
        "I was raped.", "He was charged with murder.",
        # Other meanings
        "He was lying on the ground.", "He framed the picture.", "He planted a tree.",
        "The car was manufactured in 2010.",
    ],
)
def test_left_as_written(engine, text):
    assert narrative(report(engine, text)) == text


@pytest.mark.parametrize(
    ("text", "events"),
    [
        ("I was falsely arrested.", ["Reporter was arrested."]),
        ("I was searched by Officer Smith.", ["Officer Smith searched Reporter."]),
        ("Officer Smith was hit by Marcus Johnson.", ["Marcus Johnson hit Officer Smith."]),
        ("Marcus Johnson was arrested.", ["Marcus Johnson was arrested."]),
        ("I lied to the officer.", ["Reporter lied to the officer."]),
        # Accusations are not observations
        ("I was raped by Officer Smith.", []),
        ("Officer Smith was robbed by Marcus Johnson.", []),
        ("Marcus Johnson robbed Officer Smith.", []),
        ("Officer Smith lied to me.", []),
    ],
)
def test_observed_events(engine, text, events):
    assert observed(report(engine, text)) == events
