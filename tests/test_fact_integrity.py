"""
Fact integrity: the report must never say more than the narrator did.

Each case here was a real failure: a denial, an accusation or a hypothetical
came out as an observed event, words were credited to a person who is not in
the narrative, or a rewrite changed who was harmed.
"""

import re
from pathlib import Path

import pytest

from nnrt.cli.main import setup_default_pipeline, setup_raw_pipeline
from nnrt.core.context import TransformRequest
from nnrt.core.engine import Engine
from nnrt.nlp.factuality import assess_factuality
from nnrt.nlp.referents import infer_gender
from nnrt.nlp.spacy_loader import get_nlp
from nnrt.output.structured import build_structured_output

pytestmark = pytest.mark.integration

NARRATIVE = Path(__file__).parent / "fixtures" / "stress_test_narrative.txt"

# Same story, different people. Nothing may depend on the original names.
RENAMED = {
    "Jenkins": "Okafor", "Rodriguez": "Lindqvist", "Williams": "Tanaka",
    "Marcus": "Dmitri", "Johnson": "Petrov", "Patricia": "Ingrid", "Chen": "Halvorsen",
    "Amanda": "Leila", "Foster": "Haddad", "Sarah": "Priya", "Monroe": "Kaplan",
    "Michael": "Anders", "Thompson": "Novak", "Jennifer": "Yasmin", "Walsh": "Quispe",
}


@pytest.fixture(scope="module")
def engine():
    eng = Engine()
    setup_default_pipeline(eng)
    setup_raw_pipeline(eng)
    return eng


def run(engine, text, pipeline="default", mode="strict"):
    request = TransformRequest(text=text, metadata={"selection_mode": mode})
    result = engine.transform(request, pipeline)
    assert result.status.value == "success", result.diagnostics
    return result


def observed(report: str) -> list[str]:
    match = re.search(r"OBSERVED EVENTS \(STRICT.*?(?=\n[A-Z][^\n]*\n─)", report, re.S)
    lines = match.group(0).splitlines() if match else []
    return [line.strip()[2:] for line in lines if line.strip().startswith("•")]


@pytest.mark.parametrize(("text", "word", "expected"), [
    ("I did not hit Officer Smith.", "hit", "denied"),
    ("I never pushed the officer.", "pushed", "denied"),
    ("Nobody hit the officer.", "hit", "denied"),
    ("I did not hit or push the officer.", "push", "denied"),
    ("He left without hitting me.", "hitting", "denied"),
    ("Officer Smith said I attacked him.", "attacked", "reported"),
    ("I attacked him, Officer Smith said.", "attacked", "reported"),
    ("According to Officer Smith, I hit him.", "hit", "reported"),
    ("Officer Smith accused me of hitting him.", "hitting", "reported"),
    ("I heard that Officer Smith hit my brother.", "hit", "reported"),
    ("Officer Smith said that he saw me push his partner.", "push", "reported"),
    ("If I had moved, Officer Smith would have shot me.", "moved", "hypothetical"),
    ("If I had moved, Officer Smith would have shot me.", "shot", "hypothetical"),
    ("Officer Smith asked whether I had stolen the car.", "stolen", "hypothetical"),
    ("Officer Smith tried to grab my phone.", "grab", "unrealized"),
    ("Officer Smith ordered me to leave the car.", "leave", "unrealized"),
    ("Maybe I pushed Officer Smith.", "pushed", "uncertain"),
    ("Did I hit Officer Smith?", "hit", "question"),
    ('Officer Smith shouted "I hit him" at me.', "hit", "quoted"),
    ("I hit Officer Smith.", "hit", "asserted"),
    ("I saw Officer Smith punch Marcus.", "punch", "asserted"),
    ("Marcus Johnson started recording on his phone.", "recording", "asserted"),
    ("I did not move when Officer Smith hit me.", "hit", "asserted"),
    ("I was so scared I froze in place.", "froze", "asserted"),
])
def test_factuality(text, word, expected):
    token = next(t for t in get_nlp()(text) if t.text == word)
    assert assess_factuality(token).value.value == expected


@pytest.mark.parametrize("mode", ["strict", "full", "timeline", "events", "recompose"])
@pytest.mark.parametrize("text", [
    "I did not hit Officer Smith.",
    "I never pushed Officer Smith.",
    "Officer Smith said I attacked him.",
    "Officer Jones claimed that I hit his partner.",
    "Officer Smith asked whether I had stolen the car.",
    "If I had pushed Officer Smith, he would have shot me.",
    "Officer Smith tried to grab my phone.",
    "I thought Officer Smith would hit me.",
])
def test_unasserted_events_are_not_observed(engine, text, mode):
    assert observed(run(engine, text, mode=mode).rendered_text) == []


def test_accusation_against_narrator_is_not_an_event(engine):
    """The README quickstart sentence used to yield 'Reporter resisted.'"""
    text = "Officer Smith grabbed me and shouted that I was resisting."
    result = run(engine, text)
    assert observed(result.rendered_text) == ["Officer Smith grabbed Reporter."]

    output = build_structured_output(result, text)
    assert "that I was resisting" not in [s.text for s in output.observed_events]
    assert {e.description: e.factuality for e in output.events}["that I was resisting"] == "reported"


def test_asserted_event_against_narrators_interest_is_kept(engine):
    """The guard must not become a bias in the narrator's favour."""
    assert observed(run(engine, "I hit Officer Smith.").rendered_text) == ["Reporter hit Officer Smith."]


@pytest.mark.parametrize(("text", "expected"), [
    ("The man attacked her.", "The man made physical contact with her."),
    ("Officer Smith said I attacked him.", "Officer Smith said I made physical contact with him."),
    ("He wanted to intimidate me.", "He appeared to want to intimidate me."),
    ("He tried to provoke me.", "He appeared to try to provoke me."),
    ("I tried to defend myself.", "I tried to defend myself."),
    ("The thug hit me.", "The individual hit me."),
    ("Those thugs hit me.", "Those individuals hit me."),
    ("The thug cop grabbed me.", "The officer grabbed me."),
    ("He tortured me for an hour.", "He allegedly tortured me for an hour."),
])
def test_rewrites_keep_who_did_what(engine, text, expected):
    assert run(engine, text, "raw").rendered_text == expected


def test_handcuffs_stay_on_the_right_person(engine):
    report = run(engine, "Officer Smith put handcuffs on him.").rendered_text
    assert "handcuffs on Reporter" not in report


def test_ambiguous_pronoun_is_not_given_a_name(engine):
    text = "Officer Smith and Officer Jones arrived. He grabbed my arm."
    assert not any("grabbed" in event for event in observed(run(engine, text).rendered_text))


def test_quote_with_pronoun_speaker_is_unresolved(engine):
    text = 'Officer Smith and Officer Jones arrived. He said "Not today" and left.'
    report = run(engine, text).rendered_text
    assert "SPEAKER UNRESOLVED" in report
    assert not re.search(r"• .*: Not today", report)


@pytest.fixture(scope="module")
def reports(engine):
    original = NARRATIVE.read_text(encoding="utf-8")
    renamed = original
    for old, new in RENAMED.items():
        renamed = renamed.replace(old, new)
    return tuple(run(engine, text).rendered_text for text in (original, renamed))


def test_no_person_from_outside_the_narrative(reports):
    leaked = [name for name in RENAMED if re.search(rf"\b{name}\b", reports[1], re.IGNORECASE)]
    assert leaked == []


def test_quotes_do_not_depend_on_names(reports):
    def quotes(report):
        return [
            line.split(": ", 1)[1] for line in report.splitlines()
            if re.match(r"  • [\w. ]+ (said|asked|yelled|threatened|shouted|told): ", line)
        ]
    assert quotes(reports[0]) == quotes(reports[1]) != []


@pytest.mark.parametrize(("label", "gender"), [
    ("Mrs. Lee", "female"), ("Mr. Lee", "male"), ("Officer Lee", None), ("Ingrid Halvorsen", None),
])
def test_job_title_does_not_imply_gender(label, gender):
    assert infer_gender(label) == gender


def test_an_event_is_not_both_observed_and_rejected(engine):
    report = run(engine, "Officer Smith grabbed me and shouted that I was resisting.").rendered_text
    assert "Officer Smith grabbed Reporter." in observed(report)
    assert "Actor is not a proper noun: 'Smith'" not in report


@pytest.mark.parametrize("phrase", ["an hour", "a uniform", "a one-way street", "an unmarked car", "a knife"])
def test_articles_are_not_broken(engine, phrase):
    text = f"I saw {phrase}."
    assert text in run(engine, text).rendered_text
