"""The measuring script of the details milestone must see the faults it reports as zero."""

import importlib.util
import json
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


def test_somebody_s_partner_is_not_a_second_name():
    assert script._truth_people("person: Dan Marsh — officer\nperson: Officer Marsh's partner — unnamed") == ["Dan Marsh"]


def test_a_person_under_place_and_a_word_nobody_listed_are_seen(monkeypatch):
    place = {"label": "Place 1", "kind": "place", "said": ["Manager Angela Moss"]}
    found = _measure(monkeypatch, "Person 1 left.", [place, _person("Person 1", "Supervisor")])
    assert found["wrong_kinds"] == ["a: Manager Angela Moss is no place"]
    assert found["people_the_writer_did_not_list"] == ["a: Supervisor"]


def test_a_nickname_that_stays_is_seen():
    truth = 'person: Sheila — agent\nperson: Dan Marsh — driver; "Marsh"\nnickname/description: "Dolly" — a nurse'
    assert script._truth_short_names(truth, "Sheila, Marsh and Dolly.") == ["Dolly", "Sheila"]


def test_accusations_are_read_however_the_writer_heads_them():
    assert script._truth_accusations('accusation: "He lied" — him') == ["He lied"]
    assert script._truth_accusations('accusations: "He lied" — him; "a thief" — her') == ["He lied", "a thief"]


def test_an_incident_is_no_id():
    assert script._truth_numbers("number: WS-24-0221 — incident report number, narrator's") == {"ws-24-0221": "number"}


def test_numbers_are_read_in_every_layout():
    assert script._truth_numbers("number: 4471 — badge number — Marsh's") == {"4471": "badge"}
    assert script._truth_numbers("number: 4471 (badge number, Marsh's)") == {"4471": "badge"}
    assert script._truth_numbers("number: 4471, badge number, Marsh's") == {"4471": "badge"}
    assert script._truth_numbers("number: 14 — other — number of nights") == {}


def test_a_line_that_cannot_be_read_is_listed():
    truth = "person: Dan Marsh — driver\nnumber: badge 4471 of Marsh\nnumber: none\naccusations: He lied\nnumber: 5512 — badge number"
    assert script._unread(truth) == ["number: badge 4471 of Marsh", "accusations: He lied"]


def test_a_layout_that_cannot_be_read_at_all_is_listed():
    assert script._unread("* Dan Marsh\n* 4471") == ["nothing read about people", "nothing read about numbers"]


def test_only_the_last_version_of_a_narrative_counts(tmp_path):
    items = [{"id": i, "text": t, "truth": "- person: Dan Marsh, driver"} for i, t in (("a", "First."), ("b", "Other."), ("a", "Again."))]
    (tmp_path / "x.json").write_text(json.dumps(items), encoding="utf-8")
    found = script.read_set(tmp_path / "x.json")
    assert [i["text"] for i in found] == ["Again.", "Other."]
    assert script._truth_people(found[0]["truth"]) == ["Dan Marsh"]


def test_a_name_joined_with_a_nickname_is_listed(monkeypatch):
    found = _measure(monkeypatch, "Person 1 left.", [_person("Person 1", "Angela Moss", "Moss", "Sparks")])
    assert found["names_joined_with_a_nickname"] == ["a: Person 1 is ['Angela Moss', 'Moss', 'Sparks']"]


def test_the_time_is_measured_for_both_kinds_of_report():
    found = script.measure_time([{"text": "Officer Greg Hanson hit me."}, {"text": "I left."}], rounds=1)
    assert found["stories"] == 2 and found["characters_per_story"] == 17
    assert found["ms_normal"] > 0 and found["ms_details"] > 0
