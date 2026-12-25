"""The scoring of the accusation table, checked on invented texts. Learning itself needs scikit-learn."""

import importlib.util
import sys
from pathlib import Path

import pytest

from factualreport import Engine
from ntnrt.nlp.accusation_table import find_passages, patterns, sums_of, words_of
from ntnrt.nlp.accusation_table import table as the_table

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
    words = [w for _, _, w in words_of(TEXT)]
    sums = [1.0 if w in {"without", "my", "consent", "lied"} else -1.0 for w in words]
    assert table.entries(_complaint(), sums, 0) == [_span("without my consent"), _span("lied")]
    assert table.entries(_complaint(marked=[_span("lied")]), sums, 0) == [_span("without my consent")]
    assert table.entries(_complaint(), sums, 0, [_span("lied")]) == [_span("lied"), _span("without my consent")]


def test_the_score():
    result = table.score([_complaint()], [[_span("lied"), _span("charged")]])
    assert result == {"per report": 2, "missed, second judge": 0.5, "missed, both judges": 0, "useless": 0.5}


def test_what_ntnrt_marks_is_not_missed():
    assert table.score([_complaint(marked=[_span("lied")])], [[]])["missed, both judges"] == 0


def test_names_are_not_learned():
    """The table may not learn that a certain company is often accused."""
    names = table.names_in(["I called Acme. They said Acme lied to me, and I told Acme so."])
    assert names == {"acme"}
    assert table.holds_name("b=acme lied", names)
    assert not table.holds_name("b=they lied", names)


def test_it_learns():
    pytest.importorskip("sklearn")
    reader = table.Reader([_complaint() for _ in range(4)])
    sums = dict(zip([w for _, _, w in words_of(TEXT)], reader.sums(reader.learn([0, 1, 2, 3]), 0), strict=True))
    assert min(sums["consent"], sums["lied"]) > max(sums["they"], sums["charged"])


# ---------------------------------------------------------------- the table in NTNRT

def test_patterns_hold_at_most_three_words():
    assert all(len(p.split("=", 1)[1].split()) <= 3 for p in the_table().weights)


def test_who_somebody_is_does_not_count():
    words = {word for p in the_table().weights if not p.startswith("c=") for word in p.split("=", 1)[1].split()}
    assert not words & table.GROUPS


@pytest.mark.parametrize("text", [
    TEXT, "", "Lied.", "He lied, he lied, and he lied to me again (without my consent)!",
    "I never agreed to the $35 fee, and they took advantage of me because I couldn't pay. I want it back.",
])
def test_the_sums_are_those_the_script_learned_with(text):
    words, known = words_of(text), the_table()
    slow = [known.constant + sum(known.weights.get(p, 0) * v for p, v in patterns(words, k).items()) for k in range(len(words))]
    assert sums_of(words) == pytest.approx(slow)


@pytest.mark.parametrize("text", [
    "They did not have my permission.",
    "I did not authorize this.",
    "It was a bait and switch.",
])
def test_an_accusation_without_an_accusing_word_is_found(text):
    [passage, *_] = find_passages(text)
    assert passage.because


def test_an_entry_says_which_words_counted():
    report = Engine().run("I called on Monday. They did not have my permission.")
    [section] = [s for s in report.data.sections if s.id == "please_check"]
    assert section.items
    assert "because of: " in report.text


def test_the_table_changes_no_sentence(monkeypatch):
    text = "I called on Monday. They did not have my permission. He lied to me."
    with_table = Engine().run(text)
    monkeypatch.setattr("ntnrt.passes.p70_render.find_passages", lambda text: [])
    without = Engine().run(text)
    assert [s for s in with_table.data.sections if s.id != "please_check"] == [
        s for s in without.data.sections if s.id != "please_check"]


@pytest.mark.parametrize("text", [
    "There was no violation of the policy.",
    "He was not in violation of the lease.",
    "He said they closed my account without telling me.",
    "Did they close my account without telling me?",
    "Nobody forced me to sign.",
    "I got a parking violation.",
])
def test_these_are_not_listed(text):
    assert not [s for s in Engine().run(text).data.sections if s.id == "please_check"]


def test_a_passage_at_the_end_of_a_sentence_stays_in_it():
    segments = Engine().run("They closed my account without permission. I went home.").result.segments
    for segment in segments:
        for doubt in segment.doubts:
            assert segment.text[doubt.start_offset:doubt.end_offset] == doubt.text != ""
