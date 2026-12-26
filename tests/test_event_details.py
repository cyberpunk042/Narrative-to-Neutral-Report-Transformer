"""When, where, with what and for what: details that the line of an event keeps, and those it must not.

Counted on 177 narratives before: the listed events had lost 592 details, 244 of them times.
"""

from __future__ import annotations

import pytest

from ntnrt.nlp.observed_events import observed_events
from ntnrt.render.event_generator import conjugate_past_tense

NAMES = ["Priya Nair", "Kevin Marsh", "Karen Doyle", "Gregory Holt", "Derek Hinton", "Jim Dwyer"]


def events(text: str) -> list[str]:
    return observed_events(text, NAMES, conjugate_past_tense)


@pytest.mark.parametrize("text, expected", [
    ("On March 14th, 2025 Priya Nair stopped me for a broken tail light.",
     "Priya Nair stopped Reporter for a broken tail light on March 14th, 2025."),
    ("Kevin Marsh borrowed my car without asking.", "Kevin Marsh borrowed Reporter's car without asking."),
    ("I was admitted to Lakeside Hospital with chest pain.", "Reporter was admitted to Lakeside Hospital with chest pain."),
    ("I spoke with a rep named Derek Hinton.", "Reporter spoke with a rep named Derek Hinton."),
    ("Jim Dwyer left without citing anyone.", "Jim Dwyer left without citing anyone."),
    ("I signed a lease at 77 Willow Court in Sacramento on August 1st.",
     "Reporter signed a lease at 77 Willow Court in Sacramento on August 1st."),
    ("I bought shoes from SoleQuest Inc. on March 15, 2024.", "Reporter bought shoes from SoleQuest Inc. on March 15, 2024."),
    ("I was suspended without pay.", "Reporter was suspended without pay."),
])
def test_the_line_keeps_what_was_said_of_the_act(text, expected):
    assert events(text) == [expected]


def test_a_time_belongs_to_its_own_act_only():
    assert events("On May 5th Karen Doyle broke the lock and carried my chairs into the street.") == [
        "Karen Doyle broke the lock on May 5th.", "Karen Doyle carried Reporter's chairs into the street."]


@pytest.mark.parametrize("text, never", [
    ("The next morning I called Karen Doyle.", "morning"),  # After what?
    ("Karen Doyle fired me for no reason.", "reason"),
    ("Priya Nair stopped me for an alleged phone violation.", "violation"),
    ("Priya Nair stopped me for a violation I did not commit.", "violation"),
    ("Karen Doyle stopped me for \"loitering\".", "for"),
    ("Kevin Marsh charged me for substandard work.", "substandard"),
    ("Kevin Marsh grabbed me without my consent.", "consent"),
    ("Kevin Marsh approached me with his hand on his gun.", "hand"),
    ("Kevin Marsh approached me with his hand on his gun.", "gun"),
    ("At about 4 PM, the store manager, Kevin Marsh, fired me.", "PM, the"),
])
def test_what_would_be_a_guess_a_judgment_or_half_a_statement_stays_out(text, never):
    assert [line for line in events(text) if never in line] == []


def test_a_shop_named_after_a_person_is_no_person():
    line, = [e for e in observed_events(
        "Mike Petrosky called me. I parked in the lot of Mike's Pizza.", ["Mike Petrosky"], conjugate_past_tense) if "parked" in e]
    assert line == "Reporter parked in the lot of Mike's Pizza."
