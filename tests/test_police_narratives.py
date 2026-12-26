"""
Faults that police stories brought to light.

The sentences are our own, modelled on the faults. Nothing here comes from the records
that were read; see docs/STATE_OF_NTNRT.md, section 5.19.
"""

import pytest

from ntnrt.core.context import TransformRequest
from ntnrt.core.engine import Engine
from ntnrt.pipelines import setup_default_pipeline
from ntnrt.render.event_generator import get_strict_event_sentences


@pytest.fixture(scope="module")
def transform():
    engine = Engine()
    setup_default_pipeline(engine)
    return lambda text: engine.transform(TransformRequest(text=text), "default")


def _events(result) -> tuple[list[str], list[str]]:
    unclear: list[str] = []
    return get_strict_event_sentences(result.segments, result.entities, unclear), unclear


@pytest.mark.parametrize("text, expected", [
    # "Responded" is an answer or a journey
    ("Sergeant Cole responded to the scene.", ["Sergeant Cole responded to the scene."]),
    ("I responded to headquarters.", ["Reporter responded to headquarters."]),
    ("The bank responded to my letter.", []),
    ("He asked who was responding to the scene.", []),
    # An order is an act; what followed is not told
    ("I ordered Mr. Reed to leave the store.", ["Reporter ordered Mr. Reed to leave the store."]),
    ("I ordered a new card to replace it.", ["Reporter ordered a new card."]),
    # Both were seen
    ("I saw a guard reach into his coat and pull out a knife.",
     ["A guard reached into the coat.", "A guard pulled out a knife."]),
    ("I saw the man get up and I left the store.", ["The man got up.", "Reporter left the store."]),
    ("Mr. Reed let go of the rope.", ["Mr. Reed let go of the rope."]),
    ("More officers came.", ["More officers came."]),
    ("The mail never came.", []),
    ("I proceeded to ring the bell to let Anna know what was going on.", ["Reporter proceeded to ring the bell."]),
    ("Reed proceeded to tell me that he threw it away.", []),
    # Read as other verbs without a hyphen
    ("Mr. Reed fell face first into the parked truck.", ["Mr. Reed fell into the parked truck."]),
    ("Marcus Hale rear ended a parked car.", ["Marcus Hale rear-ended a parked car."]),
    ("I was rear ended by a van.", ["A van rear-ended Reporter."]),
    # A rank does not end the sentence
    ("I got a call from Det. Clarke.", ["Reporter got a call from Det. Clarke."]),
    ("Sgt. Cole grabbed me. He pushed me.", ["Sgt. Cole grabbed Reporter.", "Sgt. Cole pushed Reporter."]),
    # Two sentences run together: Lane was not held
    ("As I held the bandage Officer Lane wrapped his head.", []),
    ("As I held the bandage PO Hale wrapped his head.", []),
    ("The cop car hit my car.", ["The police car hit Reporter's car."]),
])
def test_acts_in_police_stories(transform, text, expected):
    assert _events(transform(text))[0] == expected


def test_who_hit_the_guard_is_not_guessed(transform):
    """The van or the narrator: the sentence allows both."""
    listed, unclear = _events(transform("Then I saw the van come up and hit the guard."))
    assert not [e for e in listed + unclear if "hit" in e]


def test_rear_ended_is_one_verb(transform):
    listed, unclear = _events(transform("I heard about a crash in which he rear ended a parked van."))
    assert (listed, unclear) == ([], ['"He" rear-ended a parked van.'])


def test_a_prisoner_is_a_person(transform):
    listed, _ = _events(transform("The prisoner was yelling. I searched him. He pushed me."))
    assert listed == ["The prisoner was yelling.", "Reporter searched the prisoner.", "The prisoner pushed Reporter."]


def test_a_prisoner_can_be_he(transform):
    """Mr. Hale is not blamed for what the prisoner may have done."""
    listed, unclear = _events(transform("Mr. Hale was there. I searched the prisoner and he pushed me."))
    assert listed == ["Reporter searched the prisoner."]
    assert unclear == ['"He" pushed Reporter.']


def test_they_not_them(transform):
    assert _events(transform("I saw them leave the building."))[1] == ['"They" left the building.']


@pytest.mark.parametrize("text", [
    "Kevin was charged with Disorderly Conduct.",
    "My brother is Bipolar.",
    "I moved the prisoner from RMP1234 to the cell.",
    "Sector George responded to the scene.",
    "I spoke to the Sgt at the desk.",
])
def test_not_a_person(transform, text):
    people = {e.label for e in transform(text).entities}
    assert not people & {"Disorderly Conduct", "Bipolar", "RMP1234", "George", "Sgt"}


@pytest.mark.parametrize("text, people", [
    ("PO Lane grabbed me. Then Officer Lane left.", 1),
    ("Capt. Hale came in. Capt Hale sat down.", 1),
])
def test_one_person_is_listed_once(transform, text, people):
    assert len([e for e in transform(text).entities if e.label != "Reporter"]) == people


def test_george_is_a_person_if_the_story_names_him(transform):
    result = transform("Sector George arrived. My neighbor George Hale opened the door.")
    assert any("George" in e.label for e in result.entities)


@pytest.mark.parametrize("text, expected", [
    ("I was treated for a strained hamstring.", None),  # "To hamstring" somebody is an accusation
    ("The sergeant was enjoying her lunch.", None),
    ("The officer was enjoying my pain.", "The officer was described as appearing to enjoy my pain."),
    ("The cop car hit my car.", "The police car hit my car."),
    ("He was yelling and screaming at me.", "He was speaking loudly at me."),
])
def test_wording(transform, text, expected):
    segments = transform(text).segments
    assert (segments[0].neutral_text if segments[0].neutral_text != text else None) == expected


def test_unprofessionalism_is_pointed_out(transform):
    report = transform("The unprofessionalism of those officers is clear.").rendered_text
    assert '"unprofessionalism"' in report
