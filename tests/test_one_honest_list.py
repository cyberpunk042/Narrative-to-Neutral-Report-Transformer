"""Sentences without a listed event are printed once, in full, with a plain reason: quality milestone, step 3."""

import re
from pathlib import Path

import pytest
import yaml

from factualreport import Engine
from ntnrt.nlp.spacy_loader import get_nlp
from ntnrt.render.structured_v2 import _why_no_event

TITLE = "SENTENCES WITHOUT A LISTED EVENT"
CODE = re.compile(r"\b[A-Za-z]+_[A-Za-z_]+|\b[A-Za-z]+(?: [A-Z][a-z]+)*:[A-Za-z]")
STORIES = [
    story["text"] for story in yaml.safe_load(
        (Path(__file__).parents[1] / "data" / "narratives" / "narratives.yaml").read_text(encoding="utf-8"))
]


@pytest.fixture(scope="module")
def engine():
    return Engine()


def _data(report, section_id):
    return [item for s in report.data.sections if s.id == section_id for item in s.items]


def _list(report):
    return re.split(r"\n(?=[^\s─ℹ])", report.text.split(f"\n{TITLE}\n", 1)[1])[0]


def test_each_sentence_is_printed_once_and_in_full(engine):
    many = " ".join(
        f"I was released at {n} o'clock and I was not charged by the office on the other side of the town."
        for n in range(1, 16)
    )
    report = engine.run(many)
    sentences = {item.text for item in _data(report, "unresolved_events")}
    assert len(sentences) == 15  # The old lists stopped at five and at ten
    page = _list(report)
    for sentence in sentences:
        assert page.count(f'"{sentence}"') == 1
    assert "Sentences: 15." in page


def test_the_page_has_one_list_and_the_data_keeps_both(engine):
    report = engine.run("The clerks sent a letter. They laughed. The clerks lied to me.")
    assert report.text.count(TITLE) == 1
    assert "NARRATIVE EXCERPTS" not in report.text and "ACTOR UNRESOLVED" not in report.text
    excerpts, unresolved = _data(report, "excerpts"), _data(report, "unresolved_events")
    assert excerpts and [i.text for i in excerpts] == [i.text for i in unresolved]
    assert all(" " in item.note for item in excerpts)  # Words for a reader
    assert any(re.search(r"\w:\w", item.note) for item in unresolved)  # The codes, as before


@pytest.mark.parametrize("text", STORIES)
def test_no_internal_code_is_printed(engine, text):
    found = {match for match in CODE.findall(engine.run(text).text) if match not in text}
    assert not found


def test_a_quote_without_a_speaker_says_why(engine):
    report = engine.run('The clerk yelled "let go of it now" at my sister.')
    assert '• "let go of it now" (speaker given only as "the clerk")' in report.text
    assert "no_speaker" not in report.text


@pytest.mark.parametrize(("code", "reason"), [
    ("pronoun_start_no_named_actor:they", "does not say who is meant"),
    ("pronoun_start_no_named_actor:we", "NTNRT did not recognize who did what"),  # "We" is clear
    ("no_valid_actor:the", "NTNRT did not recognize who did what"),
    ("accusation:lie", "contains an accusation or a judgment"),
    ("interpretive_legal:illegal", "contains an accusation or a judgment"),
    ("conjunction_start:and", "not a full sentence"),
    ("a_rule_of_my_own:x", "NTNRT did not recognize who did what"),  # Rules can be added
])
def test_reasons_are_plain_and_true(code, reason):
    assert _why_no_event(code) == reason


# -- no sentence is left out in silence: events milestone, step 1 ----------------

TOLD_ELSEWHERE = {"narrative", "timeline", "parties", "reference_data", "questions", "original_wording", "please_check"}


def test_sentences_nobody_took_for_an_event_are_listed(engine):
    report = engine.run("The clerk handed me a form. I have a cat. Please help! I heard a loud bang. Kind regards.")
    reasons = {item.text: item.note for item in _data(report, "excerpts")}
    assert reasons == {
        "I heard a loud bang.": "NTNRT was not sure enough to list its event",
        "I have a cat.": "NTNRT saw no event in it",
        "Please help!": "NTNRT saw no event in it",
        "Kind regards.": "has no verb",
    }
    assert "The clerk handed Reporter a form." in {item.text for item in _data(report, "observed_events")}


def test_the_list_says_what_it_does_not_cover(engine):
    page = _list(engine.run("I have a cat."))
    assert "Every other sentence is in another section." in page and "some may" in page


def test_a_sentence_twice_is_printed_once(engine):
    report = engine.run("I have a cat. The clerk left. I have a cat.")
    assert _list(report).count("I have a cat") == 1


@pytest.mark.parametrize("text", STORIES)
def test_every_sentence_has_a_place(engine, text):
    """Counted another way than NTNRT does: a section repeats most of its words, or its event names one of its verbs."""
    report = engine.run(text)
    shown = []
    events = set()
    for section in report.data.sections:
        for item in section.items if section.id not in TOLD_ELSEWHERE else []:
            shown.append(_words(item.text) | _words(item.sentence or ""))
            if section.id in {"observed_events", "unclear_events", "follow_up_events"}:
                events |= _words(item.text)
    for segment in report.result.segments:
        own = _words(segment.text)
        verbs = {token.lower_ for token in get_nlp()(segment.text) if token.pos_ == "VERB"}
        assert not own or verbs & events or any(2 * len(own & other) >= min(len(own), len(other)) for other in shown), segment.text


def _words(text):
    return set(re.findall(r"[a-z0-9]+", text.lower()))
