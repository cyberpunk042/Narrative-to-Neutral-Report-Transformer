"""Removing a loaded word must not break the sentence or change what it says."""

import pytest

from ntnrt.core.context import TransformRequest
from ntnrt.core.engine import Engine
from ntnrt.pipelines import setup_default_pipeline, setup_raw_pipeline

pytestmark = pytest.mark.integration


@pytest.fixture(scope="module")
def engine():
    eng = Engine()
    setup_default_pipeline(eng)
    setup_raw_pipeline(eng)
    return eng


def narrative(engine, text: str) -> str:
    """The neutralized narrative at the end of the default report."""
    report = engine.transform(TransformRequest(text=text), "default").rendered_text
    return report.split("Review for accuracy.")[1].replace("═", "").strip()


@pytest.mark.parametrize("text", [
    # Without the modifier, each of these denies something else
    "I did not deliberately hit him.",
    "I did not intentionally push him.",
    "I did not do it on purpose.",
    "I was not completely unconscious.",
    "He did not hit me brutally.",
    "They did not use brutal force.",
    "He never acted aggressively.",
    "He left without deliberately hitting me.",
    "They were not brutal.",
    "The officer was not aggressive.",
    "He was neither violent nor aggressive.",
    "He was not a violent man.",
    "He is not a monster.",
    # The sentence needs the word
    "It was on purpose.",
    "He became violent.",
    "He looked aggressive.",
    "He called me suspicious.",
    "He kept threatening me.",
    "He treated me like an animal.",
    "Absolutely.",
    # The narrator's own admission
    "I was aggressive.",
    # Quotes are verbatim
    'He yelled "You are a psychotic maniac!" at me.',
])
def test_kept(engine, text):
    assert narrative(engine, text) == text


@pytest.mark.parametrize(("text", "expected"), [
    ("They were brutal.", "They were described as brutal."),
    ("He was absolutely vicious.", "He was described as vicious."),
    ("He was brutal and aggressive.", "He was described as brutal and aggressive."),
    ("He was tired and aggressive.", "He was tired and described as aggressive."),
    ("The officers were so brutal that I fainted.",
     "The officers were described as so brutal that I fainted."),
    ("I did not move because he was brutal.", "I did not move because he was described as brutal."),
    ("The aggressive officer shouted.", "The officer described as aggressive shouted."),
    ("An officer spoke in a hostile, aggressive tone.",
     "An officer spoke in a tone described as hostile and aggressive."),
    ("He acted viciously.", "He acted in a manner described as vicious."),
    ("He is a monster.", "He is described as a monster."),
    ("A maniac attacked me.", "An individual made physical contact with me."),
    ("The maniacs attacked me.", "The individuals made physical contact with me."),
])
def test_fitted(engine, text, expected):
    assert narrative(engine, text) == expected


@pytest.mark.parametrize(("text", "expected"), [
    ("He deliberately hit me.", "He hit me."),
    ("He hit me on purpose.", "He hit me."),
    ("He brutally hit me.", "He hit me."),
    ("They used brutal force.", "They used force."),
    ("The brutal, psychotic cops hit me.", "The officers hit me."),
    ("He clearly did not see me.", "He did not see me."),
    ("I did not see the brutal cop.", "I did not see the officer."),
])
def test_still_removed(engine, text, expected):
    """The guard must not switch neutralization off."""
    assert narrative(engine, text) == expected


def test_simile_is_removed_from_observed_events(engine):
    text = "Officer Jenkins jumped out of the car like a maniac."
    report = engine.transform(TransformRequest(text=text), "default").rendered_text
    assert "Officer Jenkins jumped out of the car." in report
    assert "maniac" not in report


def test_article_fix_leaves_the_letter_a(engine):
    text = "Grade A officers came."
    assert narrative(engine, text) == text


def test_diff_records_match_the_original_text(engine):
    text = "The hostile, aggressive officer was brutal."
    for segment in engine.transform(TransformRequest(text=text), "raw").segments:
        for change in segment.transforms:
            assert segment.text[change.start_offset:change.end_offset] == change.original_text
