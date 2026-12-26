"""A sentence stands in full under one heading, and under the right one.

Counted on 177 narratives before: 158 reports repeated something. The same sentence was a
denial, a claim, an event to look up and one that was not listed, all at once.
"""

from __future__ import annotations

import json
import re
from collections import defaultdict
from pathlib import Path

import pytest

from factualreport import Engine

STORIES = [story["text"] for story in json.loads(
    (Path(__file__).parents[1] / "data/eval/step4/blind_narratives.json").read_text(encoding="utf-8"))]
# These repeat the story, or single words of it, on purpose
OTHER = {"narrative", "timeline", "parties", "reference_data", "questions", "original_wording", "please_check",
         "unresolved_events", "not_analyzed"}


@pytest.fixture(scope="module")
def engine():
    return Engine()


def lines(report) -> dict[str, list[str]]:
    return {section.id: [item.text for item in section.items]
            for section in report.data.sections if section.id not in OTHER}


@pytest.mark.parametrize("text", STORIES)
def test_no_sentence_stands_in_full_twice(engine, text):
    places = defaultdict(list)
    for section, texts in lines(engine.run(text)).items():
        for line in texts:
            words = " ".join(re.findall(r"[a-z0-9']+", re.sub(r"\breporter\b", "i", line.lower())))
            if len(words.split()) > 5:
                places[words].append(section)
    assert {words: found for words, found in places.items() if len(found) > 1} == {}


def test_what_somebody_told_is_a_claim_even_if_the_narrator_denies_something_after_it(engine):
    said = "He told me the driver scanned it at my address, but my camera shows no one at my door."
    found = lines(engine.run(said))
    assert found["reported_claims"] == [said]
    assert said not in found.get("denials", [])
    assert "excerpts" not in found


@pytest.mark.parametrize("text", ["Officer Smith never told me why I was stopped.", "Nobody has explained how he fell."])
def test_what_nobody_told_is_a_denial(engine, text):
    found = lines(engine.run(text))
    assert found["denials"] == [text] and "reported_claims" not in found


def test_an_act_because_of_what_was_said_is_no_claim(engine):
    said = "Tom hammered on my door because he said I owe more money."
    assert said not in lines(engine.run(said)).get("reported_claims", [])


def test_a_last_clause_does_not_stand_for_the_whole_sentence(engine):
    said = ("His brother, a big guy with a beard, hammered on my door at night around 11 PM demanding "
            'I pay rent early because he said I "owe more."')
    assert any("hammered on my door" in line for texts in lines(engine.run(said)).values() for line in texts)


@pytest.mark.parametrize("text", ["I want this reported to the school board.", "Sergeant Beth Cole asked me what I saw."])
def test_a_wish_or_a_question_is_shown_whole_and_is_no_claim(engine, text):
    found = lines(engine.run(text))
    assert "reported_claims" not in found
    assert text.rstrip(".") in [line.rstrip(".") for texts in found.values() for line in texts]


def test_a_denial_is_not_called_a_sentence_without_an_event(engine):
    said = "I was released at 2 AM and I was not charged."
    found = lines(engine.run(said))
    assert found["denials"] == [said]
    assert "excerpts" not in found


def test_a_later_act_stands_once_and_with_its_details(engine):
    report = engine.run("The clerk shouted at me. The next day I contacted the manager, a tall woman named Claire Ostrowski.")
    assert [line for texts in lines(report).values() for line in texts if "contacted" in line] == [
        "The next day Reporter contacted the manager, a tall woman named Claire Ostrowski."]


def test_a_complaint_is_an_administrative_action_only(engine):
    report = engine.run("The clerk shouted at me. I filed a complaint with the city, case number AB-12-3456.")
    assert [section for section, texts in lines(report).items() if any("filed a complaint" in t for t in texts)] == [
        "administrative_actions"]


@pytest.mark.parametrize("text", [
    "He said I had a broken taillight on my car.", "He needed to cut the overtime budget.",
    "My landlord refused to fix a broken radiator for weeks.", "Somebody cut the lock on my storage unit.",
])
def test_broken_things_are_no_injuries(engine, text):
    assert "state_injury" not in lines(engine.run(text))


@pytest.mark.parametrize("text", [
    "I cut my left hand on the glass door.", "My wrist was broken in two places.", "He broke my nose with his elbow.",
])
def test_a_hurt_body_is_an_injury(engine, text):
    assert lines(engine.run(text))["state_injury"] == [text]


@pytest.mark.parametrize("text", [
    "The officer grabbed my arm.", "She took photos of my foot.", "He took it out of my hand.",
    "The officer searched me. He grabbed my arm. Then he took it.",
])
def test_nothing_is_discovered_without_a_search(engine, text):
    assert "items_discovered" not in lines(engine.run(text))


def test_what_a_search_brought_up(engine):
    found = lines(engine.run("The officer searched me. He found my wallet, some pills and a knife."))
    assert found["items_discovered"] == ["wallet", "some pills", "a knife"]


def test_only_a_medic_makes_a_medical_statement(engine):
    text = "Dr. Hall lied about it, and my son's case worker confirmed he was calm."
    assert "medical_findings" not in lines(engine.run(text))
    assert lines(engine.run("Dr. Ali examined me and confirmed that my ankle was sprained."))["medical_findings"]
