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
from ntnrt.nlp.accusing_words import without_person_labels
from ntnrt.nlp.backends.spacy_backend import get_event_extractor
from ntnrt.nlp.factuality import taken_back
from ntnrt.nlp.interfaces import EventExtractor, EventExtractResult
from ntnrt.nlp.people import settle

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
    people = settle(ctx)
    for number, (segment, following) in enumerate(zip(ctx.segments, [*ctx.segments[1:], None], strict=True)):
        # V9: Use resolved_text (with pronouns resolved) if available
        segment_text = segment.resolved_text or segment.text

        # Use the interface - not direct spaCy
        extraction_results = extractor.extract(segment_text)

        # Convert extraction results to Event IR objects
        for result in extraction_results:
            if following and result.factuality == "asserted" and (
                cue := taken_back(result.actor_mention, following.text)
            ):
                result.factuality, result.factuality_cue, result.certainty = "uncertain", cue, "uncertain"
            event = _result_to_event(
                result,
                text_to_entity,
                segment.id,
                entities=ctx.entities,
                actor=people.at(number, result.actor_start),
                target=people.at(number, result.target_start),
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
    "chief", "agent", "corporal", "trooper", "inspector", "sheriff", "professor", "coach", "superintendent",
    "reporter's",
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
    actor: str | None = None,
    target: str | None = None,
) -> Event | None:
    """
    Convert an EventExtractResult to an Event IR object.

    Args:
        actor: Who the actor's word stands for, as the report has it too. None: open
        target: The same for the one it was done to
    """
    # V5: Pronouns that need resolution
    PRONOUNS = {'he', 'she', 'they', 'it', 'him', 'her', 'them', 'i', 'me', 'myself', 'we', 'us', 'you'}

    by_label = {e.label: e for e in entities or []}

    def find_entity(mention: str) -> Entity | None:
        """Find entity from mention text."""
        if not mention:
            return None

        mention_lower = mention.lower().strip()

        # Try exact match, without "the" only for a person without a name: "the baker" is not Officer Baker
        ent = entity_lookup.get(mention_lower)
        if ent and (mention[0].isupper() or mention_lower in {"i", "me", (ent.label or "").lower()}):
            return ent
        ent = entity_lookup.get(re.sub(r"^(?:the|an?|my|his|her|their)\s", "", mention_lower))
        if ent and (ent.label or "")[:1].islower():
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

    def resolve_pronoun(pronoun: str, who: str | None) -> Entity | None:
        """The narrator for "I"; for "he" only the one person it can mean."""
        if pronoun in {'i', 'me', 'my', 'myself'}:
            return next((e for e in entity_lookup.values() if e.role == EntityRole.REPORTER), None)
        return by_label.get(who)

    # Resolve actor
    actor_id = None
    actor_label = None  # V6: Don't default to raw mention - must be resolved

    if result.actor_mention:
        mention_lower = result.actor_mention.lower().strip()

        if mention_lower in PRONOUNS:
            # V6: CRITICAL - Pronoun MUST be resolved or actor_label stays None
            # This ensures events with unresolved pronouns fail the invariant
            resolved = resolve_pronoun(mention_lower, actor)
            if resolved:
                actor_id = resolved.id
                actor_label = resolved.label
            elif actor:
                actor_label = actor  # "the security guard", "the officers"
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
            actor_ent = by_label.get(actor) or find_entity(result.actor_mention)
            if actor_ent:
                actor_id = actor_ent.id
                actor_label = actor_ent.label
            else:
                # V6: Named mention but not in entity lookup - use raw mention
                # This is acceptable (e.g., "Officer Jenkins" not yet in entities)
                is_mine = actor is not None and actor.startswith("Reporter's ")
                actor_label = actor if is_mine or mention_lower == "who" else without_person_labels(result.actor_mention)

    # Resolve target
    target_id = None
    target_label = None  # V6: Don't default to raw mention for pronouns
    target_object = None  # For non-entity targets like "the door"
    complement = result.complement

    if result.target_mention:
        mention_lower = result.target_mention.lower().strip()

        if mention_lower in PRONOUNS:
            # V6: Target is pronoun - must resolve or leave as None
            resolved = resolve_pronoun(mention_lower, target)
            if resolved:
                target_id = resolved.id
                target_label = resolved.label
            elif target:
                target_label = target
            else:
                # "I blocked him" must not shrink to "Reporter blocked"
                complement = result.target_mention
        else:
            # Not a pronoun - try entity lookup
            target_ent = by_label.get(target) or find_entity(result.target_mention)
            if target_ent:
                target_id = target_ent.id
                target_label = target_ent.label
            else:
                # V6: Non-pronoun target not in entities - it's likely an object
                # e.g., "grabbed the door" -> target_object = "the door"
                is_mine = target is not None and target.startswith("Reporter's ")
                target_object = target if is_mine else without_person_labels(result.target_mention)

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


