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


def test_marks_written_as_lines_become_places_in_the_original(tmp_path, monkeypatch):
    texts = ["I  went home.\r\n\r\nThe clerk  lied\tto me.", "He lied. She lied."]
    monkeypatch.setattr(judges, "sample_texts", lambda archive: texts)
    lines, target = tmp_path / "marks.txt", tmp_path / "judge.json"
    judges.write_parts(Path("none"), tmp_path)
    assert (tmp_path / "part0.txt").read_text(encoding="utf-8").startswith("#0 I went home. The clerk lied to me.\n#1 ")
    lines.write_text("0|The [clerk lied] to\n1|She [lied]\n", encoding="utf-8")
    judges.collect(Path("none"), lines, target)
    _, spans = judges.marks(target, texts)
    assert [texts[i][a:b] for i in (0, 1) for a, b in spans[i]] == ["clerk  lied", "lied"]
    lines.write_text("1|[lied]\n", encoding="utf-8")  # Twice in the text
    with pytest.raises(SystemExit, match="more than one"):
        judges.collect(Path("none"), lines, target)


def test_nothing_read_before_is_scored():
    """One complaint of the second sample had been read earlier; the first sample is spent as a whole."""
    second = json.loads(judges.SECOND_SAMPLE.read_text(encoding="utf-8"))["complaints"]
    first = json.loads(judges.SAMPLE.read_text(encoding="utf-8"))["complaints"]
    assert not set(first) & set(second)
    assert set(second) >= judges.READ_BEFORE_IN_SECOND


@pytest.mark.parametrize("file", [judges.SAMPLE, judges.SECOND_SAMPLE])
def test_the_repository_holds_numbers_and_no_complaint(file):
    sample = json.loads(file.read_text(encoding="utf-8"))
    assert len(set(sample["complaints"])) == judges.SIZE
    assert all(number.isdigit() for number in sample["complaints"])
