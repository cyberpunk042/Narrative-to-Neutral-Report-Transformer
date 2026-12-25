"""The list of changed words is complete: it is what a reader relies on to compare."""

import re
from collections import Counter
from pathlib import Path

import pytest
import yaml

from factualreport import Engine, Options
from factualreport.changes import find_changes
from ntnrt.ir.schema_v0_1 import Segment

NARRATIVES = yaml.safe_load((Path(__file__).parents[2] / "data/narratives/narratives.yaml").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def engine():
    return Engine()


def _words(text):
    return re.findall(r"\w(?:[\w'’-]*\w)?", text.lower())


def _narrative(report):
    return next(s.items[0].text for s in report.data.sections if s.id == "narrative")


@pytest.mark.parametrize("details", ["inline", "separate"])
def test_no_word_changes_without_being_listed(engine, details):
    for narrative in NARRATIVES:
        report = engine.run(narrative["text"], Options(details=details))
        words = Counter(_words(" ".join(s.text for s in report.result.segments)))
        for change in report.data.changes:
            words.subtract(_words(change.text))
            words.update(_words(change.replacement))
        assert +words == Counter(_words(_narrative(report))) and not -words, narrative["id"]


def test_a_change_says_what_stood_there_and_in_which_sentence(engine):
    text = "Officer Hanson clearly saw me. He is a liar.\nA massive man was screaming at me."
    changes = {(c.text, c.replacement): c.sentence for c in engine.run(text).data.changes}
    assert changes == {
        ("clearly", ""): "Officer Hanson clearly saw me.",
        ("", "described as"): "He is a liar.",
        ("massive", "large"): "A massive man was screaming at me.",
        ("screaming", "yelling"): "A massive man was screaming at me.",
    }


def test_nothing_changed_is_an_empty_list_and_no_report_is_no_list(engine):
    assert engine.run("I walked home at 5 PM.").data.changes == []
    assert engine.run("").data.changes is None


def test_a_label_stands_in_the_list_too(engine):
    report = engine.run("Greg Hanson is a liar. Greg Hanson brutally hit me.", Options(details="separate"))
    assert report.data.changes and "Hanson" not in str(report.data.changes)


def _segment(number, text, neutral=None):
    return Segment(id=str(number), start_char=0, end_char=len(text), text=text, neutral_text=neutral)


def test_a_later_step_cannot_change_a_word_unnoticed():
    segments = [_segment(1, "He came in."), _segment(2, "The thief ran away."), _segment(3, "I called.")]
    assert find_changes(segments, "He came in. The man ran away. I called.") == [("thief", "man", "The thief ran away.")]
    assert find_changes(segments, "He came in. I called.") == [("The thief ran away.", "", "The thief ran away.")]


def test_capitals_and_punctuation_are_no_changed_words():
    assert find_changes([_segment(1, "he came in , and left..")], "He came in, and left.") == []
