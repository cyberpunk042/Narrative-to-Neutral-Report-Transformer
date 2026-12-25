"""The script that tests whether a table can point at unlisted acts: events milestone, step 2."""

import importlib.util
import json
import sys
from pathlib import Path

REPO = Path(__file__).parents[1]
_file = REPO / "scripts" / "event_table.py"
sys.path.insert(0, str(_file.parent))  # It imports its neighbours
_spec = importlib.util.spec_from_file_location("event_table", _file)
table = importlib.util.module_from_spec(_spec)
sys.modules["event_table"] = table  # Its dataclasses look there
_spec.loader.exec_module(table)

TEXT = "The clerk handed me a form. I heard a loud bang and the  lamp fell."


def _place(word, did):
    return TEXT.index(word), TEXT.index(word) + len(word), did


def test_marks_are_tied_to_the_verbs_of_the_text():
    found = table.read("x", TEXT, [_place("handed", "listed"), _place("fell", "missing"), _place("bang", "missing")])
    verbs = {next(p[2:] for p in v.seen if p.startswith("w=")): v for v in found.verbs}
    assert verbs["handed"].act and not verbs["handed"].open
    assert verbs["fell"].missing and verbs["fell"].open  # Also behind two spaces, which NTNRT makes one
    assert not verbs["heard"].act and verbs["heard"].open
    assert found.unreachable == 1  # "bang" is no verb. The act counts as not found


def test_the_score_counts_what_no_verb_can_reach(monkeypatch):
    narrative = table.read("cfpb-1", TEXT, [_place("fell", "missing"), _place("bang", "missing")])
    monkeypatch.setattr(table, "_JUDGED", [narrative])
    sums = [[float(v.missing) for v in narrative.verbs]]
    assert table.score(sums, 1.0) == (0.5, 1.0)


def test_the_marks_hold_no_text():
    """Only positions of real narratives may be in the repository."""
    first = json.loads(table.FIRST.read_text(encoding="utf-8"))["narratives"]
    assert len(first) == 210
    assert {did for acts in first.values() for *_, did in acts} == {"listed", "unclear", "missing"}
    marks = json.loads(table.MARKS.read_text(encoding="utf-8"))["marks"]
    assert all(isinstance(n, int) for spans in marks.values() for span in spans for n in span)
