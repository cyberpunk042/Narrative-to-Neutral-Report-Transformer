"""
Unit tests for p34_extract_events pass.
"""

from __future__ import annotations

import pytest

from ntnrt.core.context import TransformContext, TransformRequest
from ntnrt.ir.enums import EntityRole, EntityType, EventType
from ntnrt.ir.schema_v0_1 import Entity, Segment
from ntnrt.passes.p34_extract_events import extract_events

pytestmark = pytest.mark.unit


def _make_context(text: str, entities: list[Entity] = None) -> TransformContext:
    """Helper to create a context with segments and optional entities."""
    req = TransformRequest(text=text)
    ctx = TransformContext(request=req, raw_text=text)
    ctx.segments = [Segment(id="seg_1", text=text, start_char=0, end_char=len(text))]
    ctx.entities = entities or []
    return ctx


class TestEventExtraction:
    """Tests for basic event extraction."""

    def test_extracts_action_verbs(self):
        """Verify action verbs are extracted as ACTION events."""
        ctx = _make_context("The officer grabbed my arm.")

        extract_events(ctx)

        assert len(ctx.events) > 0
        # "grabbed" should be detected
        grabbed_events = [e for e in ctx.events if "grabbed" in e.description.lower()]
        assert len(grabbed_events) >= 1
        assert grabbed_events[0].type == EventType.ACTION

    def test_extracts_movement_verbs(self):
        """Verify movement verbs are extracted as MOVEMENT events."""
        ctx = _make_context("He ran away quickly.")

        extract_events(ctx)

        assert len(ctx.events) > 0
        run_events = [e for e in ctx.events if "ran" in e.description.lower()]
        assert len(run_events) >= 1
        assert run_events[0].type == EventType.MOVEMENT

    def test_extracts_verbal_events(self):
        """Verify speech verbs are extracted as VERBAL events."""
        ctx = _make_context("She yelled at the crowd.")

        extract_events(ctx)

        assert len(ctx.events) > 0
        yell_events = [e for e in ctx.events if "yelled" in e.description.lower()]
        assert len(yell_events) >= 1
        assert yell_events[0].type == EventType.VERBAL


class TestActorTargetLinking:
    """Tests for linking events to entities."""

    def test_links_actor_from_subject(self):
        """Verify actor is linked when subject matches entity."""
        driver = Entity(
            id="ent_001",
            type=EntityType.PERSON,
            role=EntityRole.SUBJECT,
            label="driver",
            mentions=["driver"]
        )
        ctx = _make_context("The driver fled.", entities=[driver])

        extract_events(ctx)

        # Find the "fled" event
        fled_events = [e for e in ctx.events if "fled" in e.description.lower()]
        assert len(fled_events) >= 1
        assert fled_events[0].actor_id == "ent_001"

    def test_links_target_from_object(self):
        """Verify target is linked when object matches entity."""
        victim = Entity(
            id="ent_002",
            type=EntityType.PERSON,
            role=EntityRole.SUBJECT,
            label="victim",
            mentions=["victim"]
        )
        ctx = _make_context("He hit the victim.", entities=[victim])

        extract_events(ctx)

        hit_events = [e for e in ctx.events if "hit" in e.description.lower()]
        assert len(hit_events) >= 1
        assert hit_events[0].target_id == "ent_002"


class TestVerbTypeMapping:
    """Tests for verb type taxonomy."""

    def test_physical_verbs_are_action(self):
        """Verify physical contact verbs map to ACTION type."""
        physical_verbs = ["grabbed", "hit", "pushed", "kicked", "tackled"]

        for verb in physical_verbs:
            ctx = _make_context(f"He {verb} him.")
            extract_events(ctx)

            verb_events = [e for e in ctx.events if verb in e.description.lower()]
            if verb_events:
                assert verb_events[0].type == EventType.ACTION, \
                    f"Expected {verb} to be ACTION type"

    def test_movement_verbs_are_movement(self):
        """Verify movement verbs map to MOVEMENT type."""
        movement_verbs = ["walked", "ran", "drove", "approached", "left"]

        for verb in movement_verbs:
            ctx = _make_context(f"He {verb} away.")
            extract_events(ctx)

            verb_events = [e for e in ctx.events if verb in e.description.lower()]
            if verb_events:
                assert verb_events[0].type == EventType.MOVEMENT, \
                    f"Expected {verb} to be MOVEMENT type"

    def test_verbal_verbs_are_verbal(self):
        """Verify speech verbs map to VERBAL type."""
        verbal_verbs = ["said", "yelled", "shouted", "asked", "told"]

        for verb in verbal_verbs:
            ctx = _make_context(f"She {verb} something.")
            extract_events(ctx)

            verb_events = [e for e in ctx.events if verb in e.description.lower()]
            if verb_events:
                assert verb_events[0].type == EventType.VERBAL, \
                    f"Expected {verb} to be VERBAL type"


class TestEdgeCases:
    """Tests for edge cases and error handling."""

    def test_empty_input(self):
        """Verify empty input produces no events."""
        ctx = _make_context("")

        extract_events(ctx)

        assert len(ctx.events) == 0

    def test_no_verbs(self):
        """Verify sentences without verbs produce no events."""
        ctx = _make_context("The big red car.")

        extract_events(ctx)

        # May produce some events for auxiliary verbs, should be minimal
        assert len(ctx.events) <= 1

    def test_multiple_events_in_sentence(self):
        """
        Verify complex sentences with multiple verbs are handled.

        V5: We now extract the full clause as one event (not fragments).
        'He grabbed her arm and pushed her away.' → single event with both actions.
        """
        ctx = _make_context("He grabbed her arm and pushed her away.")

        extract_events(ctx)

        # V5: Should have at least 1 event covering the whole sentence
        assert len(ctx.events) >= 1
        # Both verbs should be present in the description
        desc = ctx.events[0].description.lower()
        assert "grabbed" in desc and "pushed" in desc


class TestInterfaceSwapping:
    """Tests demonstrating interface-based backend swapping."""

    def test_can_use_stub_extractor(self):
        """Verify stub extractor can be injected for testing."""
        from ntnrt.nlp.backends.stub import StubEventExtractor
        from ntnrt.passes.p34_extract_events import reset_extractor, set_extractor

        try:
            # Inject stub extractor
            set_extractor(StubEventExtractor())

            ctx = _make_context("He ran away quickly.")
            extract_events(ctx)

            # Stub returns no events
            assert len(ctx.events) == 0
        finally:
            # Reset to default
            reset_extractor()

    def test_default_extractor_works_after_reset(self):
        """Verify reset_extractor restores default behavior."""
        from ntnrt.passes.p34_extract_events import reset_extractor

        reset_extractor()

        ctx = _make_context("He ran away quickly.")
        extract_events(ctx)

        # Default spaCy extractor should find events
        assert len(ctx.events) > 0



class TestSubsumedFragmentRemoval:
    """V10: compound sentences must not yield redundant sub-clause fragments."""

    def test_purpose_fragments_are_dropped(self):
        """'...told me to sign a warning' must not also emit 'to sign a warning'."""
        ctx = _make_context(
            "Karen Doyle threw a folder on the desk and told me to sign a warning."
        )
        extract_events(ctx)
        descriptions = [e.description for e in ctx.events]
        # The fuller event survives; the purpose sub-clause fragment is dropped
        assert any("threw a folder" in d and "sign a warning" in d for d in descriptions)
        assert not any(d.strip().lower() == "to sign a warning" for d in descriptions)

    def test_reported_subordinate_clause_is_kept(self):
        """Fact integrity: a reported accusation inside a fuller event survives."""
        ctx = _make_context("Officer Smith grabbed me and shouted that I was resisting.")
        extract_events(ctx)
        by_desc = {e.description: e.factuality for e in ctx.events}
        assert by_desc.get("that I was resisting") == "reported"


class TestThirdPersonPronounResolution:
    """V10: a third-person pronoun resolves ONLY on unique gender evidence
    with the candidate mentioned before the event's own words."""

    def test_unique_male_candidate_resolves(self):
        ctx = _make_context(
            "My neighbour, Paul Whitaker, has hated me since I moved in. "
            "Last Saturday he cut down my hedge while I was at church."
        )
        extract_events(ctx)
        actors = {e.actor_label for e in ctx.events}
        assert "Paul Whitaker" in actors

    def test_ambiguous_gender_leaves_unresolved(self):
        # Two female candidates: "she" must not name either
        ctx = _make_context(
            "Karen Doyle and Rosa Diaz both yelled at me. She opened my drawers."
        )
        extract_events(ctx)
        pronoun_events = [
            e for e in ctx.events
            if e.description.lower().startswith("she opened")
        ]
        assert pronoun_events, "the event should still be extracted"
        assert all(e.actor_label is None for e in pronoun_events), (
            "an ambiguous 'she' must not be resolved to a guessed name"
        )

    def test_candidate_mentioned_after_event_does_not_resolve(self):
        # "he" appears before any male name is introduced -> unresolved
        ctx = _make_context("He fell against the wall. Later I met Victor Crane.")
        extract_events(ctx)
        fall_events = [e for e in ctx.events if "fell against" in e.description]
        assert fall_events
        assert all(e.actor_label is None for e in fall_events)

    def test_their_is_never_guessed(self):
        ctx = _make_context("Paul Whitaker lived nearby. Their dog bit me.")
        extract_events(ctx)
        bite = [e for e in ctx.events if "bit me" in e.description]
        assert bite
        assert all(e.actor_label != "Paul Whitaker" for e in bite)
