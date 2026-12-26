"""What stands under "sentences without a listed event", and what has a better place.

Counted on 177 narratives before: 907 sentences stood there. For some of them every act was
listed, others were claims, wishes, or a number that REFERENCE DATA already gave.
"""

from __future__ import annotations

import pytest

from factualreport import Engine


@pytest.fixture(scope="module")
def engine():
    return Engine()


def lines(report) -> dict[str, list[str]]:
    return {section.id: [item.text for item in section.items] for section in report.data.sections}


@pytest.mark.parametrize("text", [
    "On March 14th, 2025 Officer Priya Nair stopped me.",  # The parser gets a comma after the year
    "On July 19th, 2025 my neighbor broke my window.",
])
def test_a_sentence_with_a_year_whose_act_is_listed_is_not_called_unlisted(engine, text):
    found = lines(engine.run(text))
    assert len(found["observed_events"]) == 1 and "excerpts" not in found


@pytest.mark.parametrize("text, act", [
    ("I ordered a custom cake from the bakery.", "Reporter ordered a custom cake from the bakery."),
    ("Karen Doyle told me to sign a warning.", "Karen Doyle told Reporter to sign a warning."),
    ("Officer Priya Nair asked me to step out of the car.", "Officer Priya Nair asked Reporter to step out of the car."),
])
def test_a_request_and_an_order_are_acts(engine, text, act):
    found = lines(engine.run(text))
    assert found["observed_events"] == [act] and "excerpts" not in found


@pytest.mark.parametrize("text", [
    "Karen Doyle told me to be honest.",
    "Karen Doyle told me to 'back off'.",
    "Karen Doyle told me to think about it.",
])
def test_words_that_may_be_a_judgment_are_no_request(engine, text):
    assert not lines(engine.run(text)).get("observed_events")


def test_what_was_not_asked_is_not_listed_as_asked(engine):
    found = lines(engine.run("Karen Doyle asked me to leave and got loud."))
    assert not [act for act in found.get("observed_events", []) if "loud" in act]


@pytest.mark.parametrize("text", [
    "Officer Nguyen said my headlight was out.",
    "She told me the lot had a \"no parking\" sign.",
])
def test_what_a_person_said_is_a_claim_even_without_an_act_in_it(engine, text):
    found = lines(engine.run(text))
    assert found["reported_claims"] == [text] and "excerpts" not in found


def test_who_can_confirm_something_did_not_say_it_yet(engine):
    assert not lines(engine.run("My coworker Priscilla Lang can confirm my light was working.")).get("reported_claims")


@pytest.mark.parametrize("text", ["I want a full refund.", "I need my car back."])
def test_a_wish_is_a_wish(engine, text):
    found = lines(engine.run(text))
    assert found["reservations"] == [text.rstrip(".")] and "excerpts" not in found


def test_what_somebody_wanted_then_is_no_wish_of_today(engine):
    assert "I wanted a refund" not in lines(engine.run("I wanted a refund.")).get("reservations", [])


def test_a_number_that_reference_data_gives_is_not_repeated(engine):
    found = lines(engine.run("My case number is YRS-23-0449."))
    assert "YRS-23-0449" in found["reference_data"] and "excerpts" not in found


def test_a_number_with_something_else_keeps_its_sentence(engine):
    text = "My permit number is PHL-2024-7723 and it was valid that day."
    assert text in lines(engine.run(text))["excerpts"]


@pytest.mark.parametrize("text", [
    "I messaged Karen Doyle on eBay and she called me names.",
    "I was shopping at the Target when a manager named Karen Phillips accused me of stealing.",
])
def test_a_sentence_with_one_act_listed_and_another_not_is_pointed_out(engine, text):
    report = engine.run(text)
    assert lines(report)["observed_events"]
    listed = next(section for section in report.data.sections if section.id == "excerpts")
    assert [(item.text, item.note) for item in listed.items] == [(text, "one act of it is listed, but it tells more")]


def test_a_sentence_whose_acts_are_all_listed_is_not_pointed_out(engine):
    assert "excerpts" not in lines(engine.run("Officer Smith pushed me and kicked the door."))
