"""The scoring of the two judges, checked on invented texts before it is used."""

import importlib.util
import json
from pathlib import Path

import pytest

from factualreport import Engine

REPO = Path(__file__).parents[1]
_spec = importlib.util.spec_from_file_location("two_judges", REPO / "scripts" / "two_judges.py")
judges = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(judges)


def test_ntnrts_marks_are_found_in_the_original_text():
    """NTNRT tidies spaces and quotation marks, so its positions are not those of the text."""
    text = "I  went   home.\n\nThe clerk lied to me about “the form”.  I filed evidence of fraud with the police."
    marked, listed = judges.what_ntnrt_did(Engine(), text)
    lied, fraud = text.index("lied"), text.index("fraud")
    assert any(judges.overlaps((lied, lied + 4), span) for span in marked)
    assert [text[a:b] for a, b in listed] == ["fraud"]
    assert not any(judges.overlaps((fraud, fraud + 5), span) for span in marked)


def test_kappa():
    """The worked example of https://en.wikipedia.org/wiki/Cohen%27s_kappa: 20, 5, 10, 15 give 0.4."""
    pairs = [(True, True)] * 20 + [(True, False)] * 5 + [(False, True)] * 10 + [(False, False)] * 15
    assert judges.kappa(pairs) == pytest.approx(0.4)


def test_the_range():
    assert judges.wilson(27, 98) == "27 of 98 = 28% (20% to 37%)"  # As published in the plan


def test_sentences():
    text = "He lied. I left!\nThen nothing"
    assert [text[a:b].strip() for a, b in judges.sentences(text)] == ["He lied.", "I left!", "Then nothing"]


def test_the_repository_holds_numbers_and_no_complaint():
    sample = json.loads(judges.SAMPLE.read_text(encoding="utf-8"))
    assert len(set(sample["complaints"])) == judges.SIZE
    assert all(number.isdigit() for number in sample["complaints"])
