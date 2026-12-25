"""
Pass 40 — IR Assembly

Assembles the Intermediate Representation from components extracted by
previous passes (p32: entities, p34: events).

This pass does NOT extract entities or events — that's p32/p34's job.
This pass:
- Extracts speech acts (unique responsibility)
- Links entities to events
- Validates cross-references
- Assembles final IR structure
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

from ntnrt.core.context import TransformContext
from ntnrt.core.excerpt import shorten
from ntnrt.core.logging import get_pass_logger
from ntnrt.ir.enums import SpeechActType
from ntnrt.ir.schema_v0_1 import Entity, Event, SpeechAct
from ntnrt.nlp.factuality import is_quoted
from ntnrt.nlp.people import settle
from ntnrt.nlp.spacy_loader import get_nlp

if TYPE_CHECKING:
    from spacy.tokens import Token

PASS_NAME = "p40_build_ir"
log = get_pass_logger(PASS_NAME)



# Speech act verbs and their types (using lemmas, not past tense)
SPEECH_ACT_VERBS = {
    "say": SpeechActType.STATEMENT,
    "tell": SpeechActType.STATEMENT,
    "state": SpeechActType.STATEMENT,
    "reply": SpeechActType.STATEMENT,
    "respond": SpeechActType.STATEMENT,
    "ask": SpeechActType.QUESTION,
    "question": SpeechActType.QUESTION,
    "demand": SpeechActType.COMMAND,
    "order": SpeechActType.COMMAND,
    "command": SpeechActType.COMMAND,
    "yell": SpeechActType.STATEMENT,
    "shout": SpeechActType.STATEMENT,
    "threaten": SpeechActType.THREAT,
}


def build_ir(ctx: TransformContext) -> TransformContext:
    """
    Assemble IR from extracted components.

    This pass:
    - Uses entities from p32 (does NOT extract its own)
    - Uses events from p34 (does NOT extract its own)
    - Extracts speech acts (unique to this pass)
    - Links and validates cross-references

    If p32/p34 produced no entities/events, this pass does NOT
    fall back to inferior extraction. Empty IR = transparent failure.
    """
    if not ctx.segments:
        ctx.add_diagnostic(
            level="warning",
            code="NO_SEGMENTS",
            message="No segments to build IR from",
            source=PASS_NAME,
        )
        return ctx

    # Use entities/events from p32/p34 — NO FALLBACK EXTRACTION
    entities: list[Entity] = list(ctx.entities) if ctx.entities else []
    events: list[Event] = list(ctx.events) if ctx.events else []
    speech_acts: list[SpeechAct] = list(ctx.speech_acts) if ctx.speech_acts else []

    # Log if extraction passes produced nothing (transparent, not hidden)
    if len(entities) == 0:
        ctx.add_diagnostic(
            level="info",
            code="NO_ENTITIES",
            message="No entities from p32. IR will have no entities.",
            source=PASS_NAME,
        )

    if len(events) == 0:
        ctx.add_diagnostic(
            level="info",
            code="NO_EVENTS",
            message="No events from p34. IR will have no events.",
            source=PASS_NAME,
        )

    # Build entity lookup for speech act speaker resolution
    entity_by_role: dict[str, Entity] = {}
    for ent in entities:
        if ent.role.value not in entity_by_role:
            entity_by_role[ent.role.value] = ent

    # Extract speech acts (p40's unique responsibility)
    nlp = get_nlp()
    speech_act_counter = len(speech_acts)

    people = settle(ctx)
    by_label = {e.label: e for e in entities}

    for number, segment in enumerate(ctx.segments):
        doc = nlp(segment.text)
        segment_spans = [s for s in ctx.spans if s.segment_id == segment.id]
        span_ids = [s.id for s in segment_spans]

        for token in doc:
            # Verbs inside the quote ("that's what they all say") don't introduce it
            if token.lemma_.lower() in SPEECH_ACT_VERBS and not is_quoted(token):
                speech_type = SPEECH_ACT_VERBS.get(token.lemma_.lower(), SpeechActType.STATEMENT)
                speech_verb = token.text.lower()  # V5: Capture the actual verb form

                # Find speaker by matching subject to known entities
                speaker_id = None
                speaker_label = None
                for child in _speech_verb_subjects(token):
                    if child.dep_ == "nsubj":
                        subject_text = child.text.lower()

                        # V8.1: "I" in first-person narrative = Reporter
                        if subject_text == "i":
                            speaker_label = "Reporter"
                            # Try to find Reporter entity
                            for ent in entities:
                                if ent.role and ent.role.value == "reporter":
                                    speaker_id = ent.id
                                    break
                        else:
                            # Try to match to existing entity
                            who = people.at(number, child.idx)
                            known = by_label.get(who)
                            speaker_id = known.id if known else _resolve_speaker(child.text, entities)
                            speaker_label = who
                            if speaker_id:
                                # Get the label from the resolved entity
                                for ent in entities:
                                    if ent.id == speaker_id:
                                        speaker_label = ent.label
                                        break
                            if not speaker_label:
                                # Use the text itself as label if not resolved
                                speaker_label = child.text

                # Extract quoted content if present
                content = _extract_speech_content(segment.text)
                is_direct = '"' in segment.text or "'" in segment.text

                # V5: Detect nested quotes
                is_nested = segment.text.count('"') > 2 or segment.text.count("'") > 2

                if content and not _only_names(segment.text, content):
                    speech_act = SpeechAct(
                        id=f"speech_{speech_act_counter:03d}",
                        type=speech_type,
                        speaker_id=speaker_id,
                        content=content,
                        is_direct_quote=is_direct,
                        source_span_id=span_ids[0] if span_ids else segment.id,
                        confidence=0.8 if is_direct else 0.6,
                        # V5: New fields
                        speaker_label=speaker_label,
                        speech_verb=speech_verb,
                        is_nested=is_nested,
                        raw_text=shorten(segment.text, 200),  # Store original for context
                        # V7 / Stage 0: Classification fields
                        speaker_resolved=speaker_id is not None or speaker_label == "Reporter",
                        speaker_resolution_confidence=0.85 if speaker_id else (0.7 if speaker_label else 0.0),
                        speaker_resolution_method="entity_match" if speaker_id else ("first_person" if speaker_label == "Reporter" else None),
                        speaker_validation="valid" if speaker_id else ("pronoun_only" if speaker_label else "unknown"),
                        is_quarantined=speaker_label is None or speaker_label.strip() == "",
                        quarantine_reason="no_speaker_attribution" if (speaker_label is None or speaker_label.strip() == "") else None,
                    )
                    speech_acts.append(speech_act)
                    speech_act_counter += 1

    # Update context with assembled IR
    ctx.entities = entities
    ctx.events = events
    ctx.speech_acts = speech_acts

    log.info("assembled",
        entities=len(entities),
        events=len(events),
        speech_acts=len(speech_acts),
    )

    ctx.add_trace(
        pass_name=PASS_NAME,
        action="assembled_ir",
        after=f"{len(entities)} entities, {len(events)} events, {len(speech_acts)} speech acts",
    )

    return ctx


def _speech_verb_subjects(verb: Token) -> list[Token]:
    """
    Children of the verb that can hold its subject.

    A coordinated verb takes the subject of the verb it is joined to:
    "Officer Lee laughed and said ..." -> Lee said it.
    """
    while verb.dep_ in {"conj", "advcl", "xcomp"} and not any(c.dep_ == "nsubj" for c in verb.children):
        if verb.head.pos_ not in {"VERB", "AUX"}:
            break
        verb = verb.head
    return list(verb.children)


# "A man who goes by "Spike,"", "a woman named "Deb"", "his name tag says "Mouse""
_NAMES = re.compile(
    r"\b(?:go(?:es|ing)? by|went by|named|called|known as|nicknamed|name(?: tag)?(?: only)? (?:is|was|says|said|read|reads)|"
    r"calls?|sounded like|(?:calls|called|call) (?:him|her|them)(?:self|selves)?)(?: (?:just|only|simply))?,? [\"'“‘]$", re.IGNORECASE
)


def _only_names(text: str, content: str) -> bool:
    """The marks stand around somebody's name. Nobody said these words."""
    words = re.findall(r"[^\W\d_][\w'’.-]*", content)
    return (
        0 < len(words) <= 3 and all(w[0].isupper() for w in words) and content.rstrip()[-1:] not in {"!", "?"}
        and _NAMES.search(text[: text.find(content)]) is not None
    )


def _resolve_speaker(text: str, entities: list[Entity]) -> str | None:
    """Resolve speaker text to an entity ID."""
    text_lower = text.lower()

    # Check if text matches any entity label or mention
    for ent in entities:
        if ent.label and ent.label.lower() in text_lower:
            return ent.id
        for mention in ent.mentions:
            if isinstance(mention, str) and mention.lower() in text_lower:
                return ent.id

    return None


def _extract_speech_content(text: str) -> str:
    """Extract quoted speech content from text."""
    # Try double quotes first
    double_match = re.search(r'"([^"]+)"', text)
    if double_match:
        return double_match.group(1)

    # Try single quotes
    single_match = re.search(r"'([^']+)'", text)
    if single_match:
        return single_match.group(1)

    # No quotes - return empty (indirect speech will be handled differently)
    return ""
