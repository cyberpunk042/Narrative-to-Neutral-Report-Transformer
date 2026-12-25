"""The measuring script of the details milestone must see the faults it reports as zero."""

import importlib.util
from pathlib import Path

import pytest

from factualreport import Details

pytestmark = pytest.mark.integration

_spec = importlib.util.spec_from_file_location("eval_details", Path(__file__).parents[1] / "scripts/eval_details_step4.py")
script = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(script)

TRUTH = """person: Angela Moss — supervisor at HomeNest; "Angela Moss", "Moss"
person: Dr. Jan Kowalski — doctor; "Kowalski"
person: "a tall man" — description only
organization: HomeNest
place: 5 Elm Street, Denver"""


class _Report:
    def __init__(self, text, details):
        self.text = self.source = text
        self.details = Details.model_validate({"report_id": "x", "details": details, "mentions": []})


def _measure(monkeypatch, text, details):
    class FakeEngine:
        def run(self, *_):
            return _Report(text, details)

    monkeypatch.setattr(script, "Engine", FakeEngine)
    return script.measure([{"id": "a", "text": text, "truth": TRUTH}])


def _person(label, *said):
    return {"label": label, "kind": "person", "said": list(said)}


def test_two_people_under_one_label_are_seen(monkeypatch):
    found = _measure(monkeypatch, "Person 1 left.", [_person("Person 1", "Angela Moss", "Kowalski")])
    assert found["one_label_two_people"] == ["a: Person 1 is ['Angela Moss', 'Jan Kowalski']"]


def test_one_person_with_two_labels_is_seen(monkeypatch):
    found = _measure(monkeypatch, "Person 1 left.", [_person("Person 1", "Angela Moss"), _person("Person 2", "Moss")])
    assert found["one_person_two_labels"] == ["a: Angela Moss is ['Person 1', 'Person 2']"]


def test_a_name_that_stays_in_one_place_is_seen(monkeypatch):
    found = _measure(monkeypatch, "Person 1 left. Moss lied.", [_person("Person 1", "Angela Moss")])
    assert found["named_people_replaced"] == "1/2"
    assert found["names_left_in_report"] == ["a: Angela Moss (without a warning)"]


def test_a_company_under_person_is_seen(monkeypatch):
    found = _measure(monkeypatch, "Person 1 left.", [_person("Person 1", "HomeNest"), _person("Person 2", "Denver")])
    assert found["wrong_kinds"] == ["a: HomeNest is no person", "a: Denver is no person"]
