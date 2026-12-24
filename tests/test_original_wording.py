"""Milder words for physical acts must come with the narrator's own words."""

import pytest

from ntnrt.core.context import TransformRequest
from ntnrt.core.engine import Engine
from ntnrt.output.structured import build_structured_output
from ntnrt.pipelines import setup_default_pipeline
from ntnrt.policy.engine import get_policy_engine
from ntnrt.policy.models import RuleAction
from ntnrt.render.verbatim import ORIGINAL_WORDING_HEADER, mask_verbatim, unmask_verbatim

pytestmark = pytest.mark.integration


@pytest.fixture(scope="module")
def engine():
    eng = Engine()
    setup_default_pipeline(eng)
    return eng


def run(engine, text):
    return engine.transform(TransformRequest(text=text), "default")


def narrative(report: str) -> str:
    return report.split("Review for accuracy.", 1)[1].replace("═", "").strip()


@pytest.mark.parametrize(
    ("text", "neutral", "original", "replacement"),
    [
        ("They assaulted me.", "They made physical contact with me.", "assaulted", "made physical contact with"),
        ("He attacked me.", "He made physical contact with me.", "attacked", "made physical contact with"),
    ],
)
def test_milder_word_is_paired_with_the_original(engine, text, neutral, original, replacement):
    result = run(engine, text)
    assert narrative(result.rendered_text) == neutral
    section = result.rendered_text.split(ORIGINAL_WORDING_HEADER, 1)[1]
    assert f'• "{original}" → "{replacement}"' in section
    assert f"Reporter's sentence: {text}" in section

    [entry] = build_structured_output(result, text).original_wording
    assert (entry.original, entry.replacement, entry.sentence) == (original, replacement, text)


def test_the_sentence_is_verbatim_even_with_words_the_scrub_removes(engine):
    text = "The brutal cops attacked me by the car like a maniac."
    report = run(engine, text).rendered_text
    assert f"Reporter's sentence: {text}" in report
    assert "brutal" not in narrative(report)


@pytest.mark.parametrize("text", [
    "They slammed me against the wall.", "I was slammed to the ground.",
    "He threw me to the ground.", "I was thrown to the ground.", "They were thrown against the wall.",
    "He threw a punch.", "I threw up.", "He threw me a look.",
])
def test_slammed_and_threw_stay_as_written(engine, text):
    result = run(engine, text)
    assert narrative(result.rendered_text) == text
    assert ORIGINAL_WORDING_HEADER not in result.rendered_text


def test_every_rule_that_understates_force_keeps_the_original():
    softer = {"pushed", "moved", "made physical contact with", "making physical contact with"}
    rules = [
        r for r in get_policy_engine("law_enforcement").ruleset.rules
        if r.action is RuleAction.REPLACE and r.replacement in softer
    ]
    assert len(rules) >= 2
    assert [r.id for r in rules if not r.keep_original] == []


@pytest.mark.parametrize(
    ("text", "neutral"),
    [
        ("He wanted to kill me.", "He appeared to want to kill me."),
        ("He clearly wanted to hurt me.", "He appeared to want to hurt me."),
        ("I wanted to hurt him.", "I wanted to hurt him."),  # the narrator's own admission
        ("He suddenly and violently grabbed me.", "He grabbed me."),
        ("He's not a criminal.", "He's not a criminal."),
        ("He is a criminal.", "He is described as a criminal."),
    ],
)
def test_rewritten_sentences_stay_whole(engine, text, neutral):
    assert narrative(run(engine, text).rendered_text) == neutral


def test_observed_events_say_officer(engine):
    report = run(engine, "The cop stopped me.").rendered_text
    assert "• The officer stopped Reporter." in report


def test_masking_round_trip():
    report = f'NARRATIVE\n  a\n{ORIGINAL_WORDING_HEADER}\n───\n  • "x"\n\nNEXT\n  b'
    masked, kept = mask_verbatim(report)
    assert '"x"' not in masked and "  a" in masked and "  b" in masked
    assert unmask_verbatim(masked, kept) == report
