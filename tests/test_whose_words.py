"""No section repeats an accusation as the report's own: quality milestone, step 1."""

import re

import pytest
import yaml

from factualreport import Engine
from ntnrt.ir.schema_v0_1 import Segment, SegmentTransform
from ntnrt.render.neutral import hedged_words, in_neutral_words, quoted, with_hedges

STORY = (
    "On May 3, 2024 Officer Smith lied to me about the ticket. He harassed my sister. "
    "The bank illegally closed my account. I received a harassing letter from the bank. "
    "Dana Cole started harassing me at work. Dana Cole pushed me. "
    "I think they committed fraud and I called the police. Later I found out that he is a liar."
)
# These show the reporter's exact words, in quotation marks
QUOTED = {"excerpts", "unresolved_events", "reservations", "source_derived", "administrative_actions"}
# These are the report's own sentences
OWN = {"observed_events", "unclear_events", "follow_up_events", "timeline"}


@pytest.fixture(scope="module")
def engine():
    return Engine()


@pytest.fixture(scope="module")
def report(engine):
    return engine.run(STORY)


def _items(report, *ids):
    return [item for section in report.data.sections if section.id in ids for item in section.items]


def _lines(report, title):
    """The printed items of one section."""
    page = report.text.split(f"\n{title}\n", 1)[1].split("\n", 1)[1]
    return [line for line in re.split(r"\n(?=[^\s│ℹ⚠])", page)[0].split("\n") if re.match(r"\s+(•|-|❌) ", line)]


def test_the_timeline_uses_the_wording_of_the_narrative(report):
    told = [item.text for item in _items(report, "timeline")]
    assert "On May 3, 2024 Officer Smith allegedly lied to me about the ticket" in told
    assert "The bank closed my account" in told
    assert "Later I found out that he is described as a liar" in told


def test_the_timeline_data_keeps_the_original_sentence(report):
    originals = {item.text: item.sentence for item in _items(report, "timeline")}
    assert originals["The bank closed my account"] == "The bank illegally closed my account."
    assert originals["Dana Cole pushed me"] is None  # Nothing was changed


@pytest.mark.parametrize("title", [
    "NARRATIVE EXCERPTS (UNNORMALIZED)", "EVENTS (ACTOR UNRESOLVED)", "SOURCE-DERIVED INFORMATION",
])
def test_exact_words_stand_in_quotation_marks(report, title):
    lines = _lines(report, title)
    assert lines
    for line in lines:
        assert re.match(r'\s+(•|-|❌) ["“].*["”]$', line), line


def test_reservations_stand_in_quotation_marks(engine):
    report = engine.run("I went home. If he had lied, I would have left. Maybe he stole it.")
    lines = _lines(report, "SAID WITH A RESERVATION")
    assert lines and all(re.match(r'\s+• "', line) for line in lines)


def test_exact_words_are_not_edited(engine):
    """The last clean-up of the page used to change them: "a account" became "an account"."""
    sentence = "The clerk lied about a account of mine"
    report = engine.run(f"{sentence}. I went home.")
    assert f'"{sentence}"' in report.text


def test_an_observed_event_marks_a_judgment(report):
    assert "Reporter received an allegedly harassing letter from the bank." in [
        item.text for item in _items(report, "observed_events")]


def test_starting_to_harass_is_not_an_observed_event(report):
    events = [item.text for item in _items(report, "observed_events", "unclear_events")]
    assert "Dana Cole pushed Reporter." in events
    assert not [event for event in events if "at work" in event]
    assert "Dana Cole started allegedly harassing me at work" in [item.text for item in _items(report, "timeline")]


def test_the_reporters_own_act_stays_an_event(engine):
    events = [item.text for item in _items(engine.run("I started harassing the clerk."), "observed_events")]
    assert events == ["Reporter started harassing the clerk."]


def test_allegedly_is_explained_only_where_it_is_used(engine, report):
    note = '"Allegedly" means: the Reporter says so. It expresses neither doubt nor confirmation.'
    assert report.text.count(note) == 1
    assert note not in engine.run("Dana Cole pushed me. I went home.").text


def test_no_example_narrative_states_what_its_narrative_marks(engine):
    """Every word marked "alleged" in a narrative is marked, or in quotation marks, wherever else it stands."""
    with open("data/narratives/narratives.yaml", encoding="utf-8") as file:
        stories = [story["text"] for story in yaml.safe_load(file)]
    checked = 0
    for text in [*stories, STORY]:
        report = engine.run(text)
        for segment in report.result.segments:
            marked = {word for word, _ in hedged_words([segment])}
            for item in _items(report, *OWN):
                if item.sentence != " ".join(segment.text.split()):
                    continue
                for word in marked:
                    for use in re.finditer(rf"\b{re.escape(word)}\b", item.text, re.IGNORECASE):
                        checked += 1
                        assert re.search(r"alleged(ly)? $", item.text[: use.start()]), item.text
    assert checked


# -- the wording of a clause ---------------------------------------------------

def _segment(text, *changes, neutral=None):
    return Segment(
        id="s", text=text, start_char=0, end_char=len(text), source_line=None, neutral_text=neutral,
        transforms=[SegmentTransform(
            original_text=text[start:end], replacement_text=new, start_offset=start, end_offset=end,
            reason_code="x", reason_message="x", policy_rule_id="x") for start, end, new in changes],
    )


def test_a_clause_gets_only_its_own_changes():
    segment = _segment("He lied to me and he cheated her", (3, 3, "allegedly "), (21, 21, "allegedly "))
    assert in_neutral_words("He lied to me", segment) == "He allegedly lied to me"
    assert in_neutral_words("he cheated her", segment) == "he allegedly cheated her"
    assert in_neutral_words("lied to me", segment) == "allegedly lied to me"


def test_a_change_across_the_edge_gives_the_whole_sentence():
    segment = _segment("He was a con man here", (7, 16, "a person"), neutral="He was a person here.")
    assert in_neutral_words("man here", segment) == "He was a person here."


def test_marks_go_to_the_right_word():
    segments = [_segment("No fraud."), _segment("The fraud hurt me.", (4, 4, "alleged "))]
    assert hedged_words(segments) == {("fraud", 1): "alleged"}
    assert with_hedges("Reporter saw a fraud", segments) == "Reporter saw an alleged fraud"


def test_quotation_marks_differ_from_those_inside():
    assert quoted("He left") == '"He left"'
    assert quoted('He said "stop"') == '“He said "stop"”'
