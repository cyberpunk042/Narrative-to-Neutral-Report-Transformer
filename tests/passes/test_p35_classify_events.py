"""
Unit tests for p35_classify_events pass — camera-friendly actor validation.

Focus: generic/descriptive actors ("The man", "The police", "The officers")
must not be quarantined. Step 2 recognises them as valid start-of-sentence
actors; Check 4 (Step 2.5) and the actor_label check must agree, or these
events are wrongly sent to the EVENTS (ACTOR UNRESOLVED) quarantine.
"""

from __future__ import annotations

import pytest

from ntnrt.core.context import TransformRequest
from ntnrt.core.engine import Engine
from ntnrt.pipelines import setup_default_pipeline

pytestmark = pytest.mark.unit


@pytest.fixture(scope="module")
def engine():
    eng = Engine()
    setup_default_pipeline(eng)
    return eng


def _first_event(engine, text):
    result = engine.transform(TransformRequest(text=text), "default")
    return result.events[0] if result.events else None


class TestGenericActorsAreCameraFriendly:
    """A determiner + common-noun actor names a kind of person, which is exactly
    what a camera-friendly report should say when the narrator does not name them."""

    @pytest.mark.parametrize("text", [
        "The police arrived at 7:20 PM.",
        "The man shouted and ran toward the park.",
        "The woman called for help.",
        "The officers entered the room.",
        "A guard reached into his coat.",
        "The cyclist fell off her bike.",
    ])
    def test_generic_actor_not_quarantined(self, engine, text):
        event = _first_event(engine, text)
        assert event is not None, f"no event for {text!r}"
        assert event.is_camera_friendly, (
            f"{text!r} was quarantined: {event.camera_friendly_reason}"
        )

    def test_named_actor_still_camera_friendly(self, engine):
        event = _first_event(engine, "Officer Smith grabbed me.")
        assert event is not None
        assert event.is_camera_friendly

    def test_characterization_still_disqualified(self, engine):
        """The fix must not let characterizing labels through."""
        event = _first_event(engine, "The psychotic man grabbed me.")
        assert event is not None
        # Either quarantined for characterization, or the label was neutralised;
        # it must not pass as a clean camera-friendly event with the slur intact.
        if event.is_camera_friendly:
            assert "psychotic" not in (event.actor_label or "").lower()


class TestNeutralizedDescriptionKeepsContent:
    """V10: the neutralized description is built content-first.

    The old builder joined actor + conjugated lemma + target and silently
    dropped complements, locations and second clauses ("Oscar Lund got out of
    the van and yelled at me" -> "Oscar Lund got."). A neutral report may never
    lose content, so construction starts from the verbatim description and only
    re-expresses the narrator's pronouns.
    """

    def test_complements_and_second_clause_survive(self, engine):
        event = _first_event(engine, "Oscar Lund got out of the van and yelled at me.")
        assert event is not None
        neu = event.neutralized_description or ""
        assert "got out of the van" in neu
        assert "yelled at Reporter" in neu

    def test_narrator_pronouns_become_reporter(self, engine):
        event = _first_event(engine, "I refused to sign it.")
        assert event is not None
        assert event.neutralized_description == "Reporter refused to sign it."

    def test_possessive_and_agreement(self, engine):
        event = _first_event(engine, "I have worked at Harlow Printing for six years.")
        assert event is not None
        neu = event.neutralized_description or ""
        assert "Reporter has worked" in neu
        assert "Harlow Printing" in neu

    def test_location_and_object_survive(self, engine):
        event = _first_event(
            engine, "Officer Dana Reyes walked up to my window and asked for my license."
        )
        assert event is not None
        neu = event.neutralized_description or ""
        assert "Reporter's window" in neu
        assert "license" in neu

    @pytest.mark.parametrize("text", [
        "A security guard followed me to the exit.",
        "A neighbour filmed him.",
        "Two boys were fighting at the back.",
        "A girl was crying.",
        "One of them knocked over my table.",
        "The other guard held my arms behind my back.",
        "Someone told her that the cyclist had spat at the man.",
        "The driver walked to the back and pulled them apart.",
    ])
    def test_indefinite_and_determinate_role_actors(self, engine, text):
        event = _first_event(engine, text)
        assert event is not None
        assert event.is_camera_friendly, f"{text!r} quarantined: {event.camera_friendly_reason}"

    def test_bare_role_without_determiner_still_quarantined(self, engine):
        """'driver opened the door' names nobody; the determiner is the actor."""
        event = _first_event(engine, "driver opened the door")
        assert event is not None
        assert not event.is_camera_friendly


class TestDateAndInanimateSubjects:
    """V10: spaCy misparses a leading date as the subject ("On January 8th,
    2025 the heater broke" -> actor "2025"); the extractor now takes the
    nearest real subject. State/change verbs with inanimate or kin subjects
    are reportable as themselves."""

    def test_date_is_not_an_actor(self, engine):
        event = _first_event(engine, "On January 8th, 2025 the heater broke.")
        assert event is not None
        assert event.actor_label != "2025"
        assert event.is_camera_friendly, event.camera_friendly_reason

    def test_possessive_kin_actor(self, engine):
        event = _first_event(engine, "My father lives at Willow House.")
        assert event is not None
        assert event.is_camera_friendly, event.camera_friendly_reason

    def test_inanimate_subject_of_state_verb(self, engine):
        event = _first_event(engine, "The apartment got cold.")
        assert event is not None
        assert event.is_camera_friendly, event.camera_friendly_reason

    def test_one_of_them_is_an_actor(self, engine):
        """'One' is a NUM, but its of-PP makes it an indefinite actor."""
        event = _first_event(engine, "One of them knocked over my table.")
        assert event is not None
        assert event.is_camera_friendly, event.camera_friendly_reason


class TestRepairedFragmentRules:
    """cf_conjunction_start and cf_verb_start never compiled (inline (?i) flag
    after ^). Repaired 2026-12-24; the golden reports were compared before/after
    and are identical. These lock the repaired behaviour."""

    def test_conjunction_start_is_disqualified(self, engine):
        event = _first_event(engine, "But he grabbed my arm anyway.")
        assert event is not None
        assert not event.is_camera_friendly
        assert event.camera_friendly_reason.startswith("conjunction_start")

    def test_verb_start_is_disqualified(self, engine):
        event = _first_event(engine, "Grabbed my arm without warning.")
        assert event is not None
        assert not event.is_camera_friendly
        assert event.camera_friendly_reason.startswith("verb_start_no_actor")

    def test_a_real_actor_still_passes(self, engine):
        event = _first_event(engine, "The man arrived.")
        assert event is not None
        assert event.is_camera_friendly, event.camera_friendly_reason
