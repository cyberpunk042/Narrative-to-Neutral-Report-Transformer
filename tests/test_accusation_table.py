"""The scoring of the accusation table, checked on invented texts. Learning itself needs scikit-learn."""

import importlib.util
import sys
from pathlib import Path

import pytest

_file = Path(__file__).parents[1] / "scripts" / "accusation_table.py"
_spec = importlib.util.spec_from_file_location("accusation_table", _file)
table = importlib.util.module_from_spec(_spec)
sys.modules["accusation_table"] = table  # Its dataclass looks there
_spec.loader.exec_module(table)

TEXT = "They charged me without my consent. He lied."


def _span(words):
    return TEXT.index(words), TEXT.index(words) + len(words)


def _complaint(marked=()):
    return table.Complaint(TEXT, [_span("lied")], [_span("without my consent"), _span("lied")], list(marked), [])


def test_neighbouring_words_make_one_entry():
    words = [w for _, _, w in table.words_of(TEXT)]
    chance = [0.9 if w in {"without", "my", "consent", "lied"} else 0.1 for w in words]
    assert table.entries(_complaint(), chance, 0.5) == [_span("without my consent"), _span("lied")]
    assert table.entries(_complaint(marked=[_span("lied")]), chance, 0.5) == [_span("without my consent")]


def test_the_score():
    result = table.score([_complaint()], [[_span("lied"), _span("charged")]])
    assert result == {"per report": 2, "missed, second judge": 0.5, "missed, both judges": 0, "useless": 0.5}


def test_what_ntnrt_marks_is_not_missed():
    assert table.score([_complaint(marked=[_span("lied")])], [[]])["missed, both judges"] == 0


def test_patterns_hold_at_most_three_words():
    words = table.words_of(TEXT)
    assert all(len(p.split("=", 1)[1].split()) <= 3 for k in range(len(words)) for p in table.patterns(words, k))


def test_it_learns():
    pytest.importorskip("sklearn")
    learned = table.learn([_complaint() for _ in range(4)])
    chance = dict(zip([w for _, _, w in table.words_of(TEXT)], table.chances(learned, TEXT), strict=True))
    assert min(chance["consent"], chance["lied"]) > max(chance["they"], chance["charged"])
