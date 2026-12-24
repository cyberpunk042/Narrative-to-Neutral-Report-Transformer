"""
Unit tests for p35_classify_events pass — camera-friendly actor validation.

Focus: generic/descriptive actors ("The man", "The police", "The officers")
must not be quarantined. Step 2 recognises them as valid start-of-sentence
actors; Check 4 (Step 2.5) and the actor_label check must agree, or these
events are wrongly sent to the EVENTS (ACTOR UNRESOLVED) quarantine.
"""

from __future__ import annotations

import pytest

from ntnrt.cli.main import setup_default_pipeline
from ntnrt.core.context import TransformRequest
from ntnrt.core.engine import Engine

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
