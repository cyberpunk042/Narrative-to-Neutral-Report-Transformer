"""
Pass 34 — Event Extraction

Extracts events (actions, interactions) by using the EventExtractor interface
and linking results to the high-fidelity entities extracted in Pass 32.

This pass:
- Delegates NLP extraction to EventExtractor interface
- Links extracted events to entities from p32
- Assembles Event IR objects
- Does NOT directly access spaCy (that's the backend's job)
"""

import re
from typing import Any

from ntnrt.core.context import TransformContext
from ntnrt.core.ids import new_id
from ntnrt.core.logging import get_pass_logger
from ntnrt.ir.enums import EntityRole
from ntnrt.ir.schema_v0_1 import Entity, Event
from ntnrt.nlp.backends.spacy_backend import get_event_extractor
from ntnrt.nlp.factuality import taken_back
from ntnrt.nlp.interfaces import EventExtractor, EventExtractResult
from ntnrt.nlp.referents import infer_gender

PASS_NAME = "p34_extract_events"
log = get_pass_logger(PASS_NAME)

# Default extractor (can be swapped for testing)
_extractor: EventExtractor | None = None


def get_extractor() -> EventExtractor:
    """Get the event extractor instance."""
    global _extractor
    if _extractor is None:
        _extractor = get_event_extractor()
    return _extractor


def set_extractor(extractor: EventExtractor) -> None:
    """Set a custom extractor (for testing)."""
    global _extractor
    _extractor = extractor


def reset_extractor() -> None:
    """Reset to default extractor."""
    global _extractor
    _extractor = None


# -----------------------------------------------------------------------------
# Pass Implementation
# -----------------------------------------------------------------------------

def extract_events(ctx: TransformContext) -> TransformContext:
    """
    Extract events using the EventExtractor interface.

    This pass:
    1. Uses EventExtractor to get raw extraction results
    2. Links actor/target mentions to entities from p32
    3. Creates Event IR objects
    """
    events: list[Event] = []
    extractor = get_extractor()

    # Build Entity Lookup for linking
    text_to_entity = _build_entity_lookup(ctx.entities)

    # Process each segment using the interface
    for segment, following in zip(ctx.segments, [*ctx.segments[1:], None], strict=True):
        # V9: Use resolved_text (with pronouns resolved) if available
        segment_text = segment.resolved_text or segment.text

        # Use the interface - not direct spaCy
        extraction_results = extractor.extract(segment_text)

        # Convert extraction results to Event IR objects
        for result in extraction_results:
            # V10: text before this event's own span — the recency evidence a
            # third-person pronoun needs ("Paul Whitaker ... He fell").
            before = segment_text[: result.source_start]
            if following and result.factuality == "asserted" and (
                cue := taken_back(result.actor_mention, following.text)
            ):
                result.factuality, result.factuality_cue, result.certainty = "uncertain", cue, "uncertain"
            event = _result_to_event(
                result,
                text_to_entity,
                segment.id,
                entities=ctx.entities,
                before_text=before,
            )
            if event:
                _link_event_to_statement(event, result, ctx, segment)
                events.append(event)

    # V10: Drop fragment events that are already covered by a fuller event.
    # The extractor makes one event per main-clause verb, so a sentence like
    # "Karen Doyle threw a folder and told me to sign a warning" yields the
    # whole event plus the sub-clauses "told me to sign a warning" and
    # "to sign a warning". Those fragments are redundant noise in the
    # excerpt/quarantine sections: an event whose text appears verbatim inside
    # another event's description adds nothing and only garbles the report.
    events = _drop_subsumed_fragments(events)

    ctx.events = events

    # Count by type
    type_counts: dict[str, int] = {}
    for evt in events:
        type_counts[evt.type.value] = type_counts.get(evt.type.value, 0) + 1

    log.info("extracted",
        total_events=len(events),
        backend=extractor.name,
        **type_counts,
    )

    ctx.add_trace(
        pass_name=PASS_NAME,
        action="extracted_events",
        after=f"{len(events)} events extracted (via {extractor.name})",
    )

    return ctx


def _drop_subsumed_fragments(events: list[Event]) -> list[Event]:
    """Drop events whose text is already contained in a fuller event.

    The extractor emits one event per main-clause verb, so compound sentences
    produce a whole event plus redundant sub-clause fragments ("...and told me
    to sign a warning" -> "told me to sign a warning", "to sign a warning").
    A fragment that appears verbatim inside another event's description adds no
    information and only garbles the excerpt/quarantine sections, so it is
    removed. The fullest event is kept; only strict sub-spans are dropped, so
    two distinct events that merely share a word are both preserved.

    Fact integrity is preserved: only fragments that carry no independent
    commitment are dropped. An event whose factuality is reported / denied /
    uncertain / hypothetical / question / quoted carries meaning of its own (an
    accusation attributed to someone, a denial, a belief) and must survive in
    the IR even when its words also appear inside a fuller event (see
    tests/test_fact_integrity.py). The drop targets are the two factuality
    values that are pure sub-clause noise: asserted (the same words are already
    reported by the fuller event) and unrealized (purpose/attempt fragments like
    "to sign a warning", "to get rid of me").
    """
    def norm(text: str) -> str:
        return re.sub(r"\s+", " ", text.strip().lower().rstrip(".!?,;:"))

    _DROP_FACTUALITY = {"asserted", "unrealized"}

    kept: list[Event] = []
    # Descriptions of the events we are keeping, normalised, longest first
    kept_texts: list[str] = []
    for event in sorted(events, key=lambda e: len(e.description), reverse=True):
        description = norm(event.description)
        if not description:
            continue
        # Is this event's text a substring of an already-kept (fuller) event?
        subsumed = any(description in fuller for fuller in kept_texts)
        if subsumed and event.factuality in _DROP_FACTUALITY:
            # Pure redundancy: the same words are already reported, or the
            # fragment is a purpose/attempt sub-clause of a fuller event.
            continue
        kept.append(event)
        kept_texts.append(description)
    # Restore the original order
    kept_ids = {id(e) for e in kept}
    return [e for e in events if id(e) in kept_ids]


# Titles and roles describe many people; "officer" alone must not pick one of them.
_SHARED_WORDS = {
    "officer", "officers", "sergeant", "detective", "deputy", "captain", "lieutenant",
    "police", "cop", "cops", "doctor", "nurse", "constable", "principal", "judge", "attorney",
    "mrs", "miss", "the", "individual", "unidentified",
}


def _link_event_to_statement(
    event: Event, result: EventExtractResult, ctx: TransformContext, segment: Any
) -> None:
    """Record which statement the event's words stand in.

    The statement is the one whose text contains the event's own span; when the
    event's words are not found (the extractor paraphrased), the whole segment
    stands as one statement's span.
    """
    start = segment.start_char + getattr(result, "source_start", 0)
    end = segment.start_char + getattr(result, "source_end", 0)
    best: tuple[int, str] | None = None
    for stmt in ctx.atomic_statements or []:
        if stmt.segment_id != segment.id:
            continue
        if stmt.span_start <= start and end <= stmt.span_end:
            size = stmt.span_end - stmt.span_start
            if best is None or size < best[0]:
                best = (size, stmt.id)
    if best is None:
        for stmt in ctx.atomic_statements or []:
            if stmt.segment_id == segment.id:
                best = (0, stmt.id)
                break
    if best is not None:
        event.source_statement = best[1]
    # V10: keep the narrator's full sentence — a reported event's description
    # is often a complement fragment, and the sentence carries the speaker.
    if getattr(result, "source_sentence", None):
        event.source_sentence = result.source_sentence


def _build_entity_lookup(entities: list[Entity]) -> dict[str, Entity]:
    """Build a text -> entity lookup. Text that fits several entities is left out."""
    candidates: dict[str, list[Entity]] = {}

    def add(text: str, ent: Entity) -> None:
        known = candidates.setdefault(text.lower(), [])
        if not any(k.id == ent.id for k in known):
            known.append(ent)

    for ent in entities:
        for mention in ent.mentions:
            # Mentions are span IDs (span_XXX), text fallbacks (text:XXX) or plain text
            if isinstance(mention, str) and not mention.startswith("span_"):
                add(mention.removeprefix("text:"), ent)

        if ent.label:
            add(ent.label, ent)
            for part in re.findall(r"[\w'-]+", ent.label):
                if len(part) > 2 and part.lower() not in _SHARED_WORDS:
                    add(part, ent)

    return {text: ents[0] for text, ents in candidates.items() if len(ents) == 1}


def _result_to_event(
    result: EventExtractResult,
    entity_lookup: dict[str, Entity],
    segment_id: str,
    entities: list[Entity] | None = None,
    before_text: str = "",
) -> Event | None:
    """
    Convert an EventExtractResult to an Event IR object.
    """
    # V5: Pronouns that need resolution
    PRONOUNS = {'he', 'she', 'they', 'it', 'him', 'her', 'them', 'i', 'me', 'myself', 'we', 'us', 'you'}

    entities = entities or []
    _reporter_id = next(
        (e.id for e in entities if e.role == EntityRole.REPORTER), None
    )

    def find_entity(mention: str) -> Entity | None:
        """Find entity from mention text."""
        if not mention:
            return None

        mention_lower = mention.lower().strip()

        # Try exact match
        ent = entity_lookup.get(mention_lower)
        if ent:
            return ent

        # Try stripping determiners (the, a, an)
        determiners = {"the ", "a ", "an ", "my ", "his ", "her ", "their "}
        for det in determiners:
            if mention_lower.startswith(det):
                stripped = mention_lower[len(det):]
                ent = entity_lookup.get(stripped)
                if ent:
                    return ent

        # Fall back to the name inside the mention, ignoring any apposition
        # ("Officer Lee, badge number 12"). A surname decides: "Detective Priya
        # Kaplan" is not "Priya Mitchell". Several names are not one entity, and
        # "the car of Oscar Lund" is not Oscar Lund.
        head = re.split(r"\s*,|\s(?:of|by|with|from|in|on|at|to|near|behind)\s", mention)[0]
        if re.search(r"\band\b", head):
            return None
        names = [
            w for w in re.findall(r"[\w'-]+", head)
            if w[0].isupper() and len(w) > 2 and w.lower() not in _SHARED_WORDS
        ]
        return entity_lookup.get(names[-1].lower()) if names else None

    def resolve_pronoun(pronoun: str, before: str = "") -> Entity | None:
        """
        Resolve first-person pronouns to the reporter.

        Third-person pronouns resolve ONLY when the evidence is unique: the
        pronoun's gender matches exactly one named non-Reporter entity, and
        that entity was mentioned in the text before this event's own words
        ("My neighbour, Paul Whitaker, has hated me. ... He fell against the
        wall." -> Paul Whitaker). Two same-gender candidates, or a candidate
        first mentioned after the event, leave the pronoun unresolved: an
        unresolved actor fails the EVENT_HAS_ACTOR invariant instead of naming
        the wrong someone. (V10: measured over the eval narratives, this
        resolves 33 pronoun-start events with zero ambiguous cases.)
        """
        if pronoun in {'i', 'me', 'my', 'myself'}:
            return next((e for e in entity_lookup.values() if e.role == EntityRole.REPORTER), None)

        gender = "female" if pronoun in {"she", "her", "hers"} else "male" if pronoun in {"he", "him", "his"} else None
        if gender is None:
            return None  # "they"/"it": plural or thing — never guess a person

        candidates = [
            e for e in entities
            if e.id != _reporter_id
            and e.label and e.label[0].isupper()
            and (e.gender or infer_gender(e.label)) == gender
        ]
        if len(candidates) != 1:
            return None
        candidate = candidates[0]
        # Recency: the candidate's name must appear before this event's words.
        # "My mother, Rosa, saw him drive the car" — Rosa is female, "him" is
        # male, so the only male candidate (Kevin Marsh, mentioned earlier) wins.
        name_word = (candidate.label or "").split()[-1].lower()
        if before and name_word not in before.lower():
            return None
        return candidate

    # Resolve actor
    actor_id = None
    actor_label = None  # V6: Don't default to raw mention - must be resolved

    if result.actor_mention:
        mention_lower = result.actor_mention.lower().strip()

        if mention_lower in PRONOUNS:
            # V6: CRITICAL - Pronoun MUST be resolved or actor_label stays None
            # This ensures events with unresolved pronouns fail the invariant
            resolved = resolve_pronoun(mention_lower, before_text)
            if resolved:
                actor_id = resolved.id
                actor_label = resolved.label
            else:
                # V6: Pronoun not resolved - leave actor_label as None
                # This will cause the event to fail EVENT_HAS_ACTOR invariant
                log.debug(
                    "unresolved_pronoun_actor",
                    pronoun=mention_lower,
                    source=result.source_sentence[:50] if result.source_sentence else None,
                )
        else:
            # Not a pronoun - try direct lookup
            actor_ent = find_entity(result.actor_mention)
            if actor_ent:
                actor_id = actor_ent.id
                actor_label = actor_ent.label
            else:
                # V6: Named mention but not in entity lookup - use raw mention
                # This is acceptable (e.g., "Officer Jenkins" not yet in entities)
                actor_label = result.actor_mention

    # Resolve target
    target_id = None
    target_label = None  # V6: Don't default to raw mention for pronouns
    target_object = None  # For non-entity targets like "the door"
    complement = result.complement

    if result.target_mention:
        mention_lower = result.target_mention.lower().strip()

        if mention_lower in PRONOUNS:
            # V6: Target is pronoun - must resolve or leave as None
            resolved = resolve_pronoun(mention_lower, before_text)
            if resolved:
                target_id = resolved.id
                target_label = resolved.label
            else:
                # "I blocked him" must not shrink to "Reporter blocked"
                complement = result.target_mention
        else:
            # Not a pronoun - try entity lookup
            target_ent = find_entity(result.target_mention)
            if target_ent:
                target_id = target_ent.id
                target_label = target_ent.label
            else:
                # V6: Non-pronoun target not in entities - it's likely an object
                # e.g., "grabbed the door" -> target_object = "the door"
                target_object = result.target_mention

    # V5: Build formatted description with resolved actors
    # Format: [ACTOR] [ACTION] [TARGET]
    formatted_parts = []
    if actor_label:
        formatted_parts.append(actor_label)
    if result.action_verb:
        formatted_parts.append(result.action_verb)
    elif result.description:
        # Fall back to first verb-like word from description
        formatted_parts.append("[action]")
    if target_label:
        formatted_parts.append(target_label)
    elif target_object:
        formatted_parts.append(target_object)

    " ".join(formatted_parts) if formatted_parts else result.description

    # V6: Create Event IR object with properly resolved fields
    # actor_label is None if actor was unresolved pronoun -> fails invariant
    return Event(
        id=new_id("evt"),
        type=result.type,
        description=result.description,  # Keep original verbatim
        source_spans=[segment_id],
        confidence=result.confidence,
        actor_id=actor_id,
        target_id=target_id,
        temporal_marker=None,
        # V6: Resolved labels for rendering
        actor_label=actor_label,  # None if unresolved pronoun
        action_verb=result.action_verb,
        target_label=target_label,  # None if unresolved pronoun
        target_object=target_object,  # Non-entity target (e.g., "the door")
        complement=complement,
        is_uncertain=result.factuality == "uncertain",
        factuality=result.factuality,
        factuality_cue=result.factuality_cue,
        certainty=result.certainty,
    )


