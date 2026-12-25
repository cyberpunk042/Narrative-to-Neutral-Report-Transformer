"""
SpaCy Backend — NLP interface implementations using spaCy.

These implementations wrap spaCy functionality behind the defined
NLP interfaces for pluggable backend support.
"""

from __future__ import annotations

import re

from ntnrt.ir.enums import EntityRole, EntityType, EventType
from ntnrt.ir.schema_v0_1 import Entity
from ntnrt.nlp.factuality import assess_factuality, certainty
from ntnrt.nlp.interfaces import (
    EntityExtractor,
    EntityExtractResult,
    EventExtractor,
    EventExtractResult,
    SpanTagResult,
)
from ntnrt.nlp.phrases import (
    direct_object,
    is_job_title_misparse,
    noun_phrase,
    verb_complement,
)
from ntnrt.nlp.quotes import find_quotes, straighten_quotes
from ntnrt.nlp.relations import find_relations
from ntnrt.nlp.spacy_loader import get_nlp, spell_out_badges
from ntnrt.nlp.voice import passive_agent, passive_auxiliaries, subject

# =============================================================================
# Constants
# =============================================================================

REPORTER_PRONOUNS = {"i", "me", "my", "mine", "myself", "we", "us", "our", "ours"}
RESOLVABLE_PRONOUNS = {
    "he", "him", "his", "himself",
    "she", "her", "hers", "herself",
    "they", "them", "their", "theirs", "themselves"
}
GENERIC_SUBJECTS = {
    "subject", "suspect", "individual", "male", "female",
    "driver", "passenger", "partner", "manager", "employee"
}
AUTHORITY_TITLES = {
    "officer", "deputy", "sergeant", "detective",
    "lieutenant", "chief", "sheriff", "trooper"
}

# Verb type mappings
VERB_TYPE_MAP = {
    # Physical actions
    "grab": EventType.ACTION,
    "hit": EventType.ACTION,
    "punch": EventType.ACTION,
    "push": EventType.ACTION,
    "shove": EventType.ACTION,
    "strike": EventType.ACTION,
    "kick": EventType.ACTION,
    "tackle": EventType.ACTION,
    "restrain": EventType.ACTION,
    "cuff": EventType.ACTION,
    "handcuff": EventType.ACTION,
    "resist": EventType.ACTION,
    # V7.4: Added missing physical actions
    "twist": EventType.ACTION,
    "slam": EventType.ACTION,
    "throw": EventType.ACTION,
    "pull": EventType.ACTION,
    "search": EventType.ACTION,
    "record": EventType.ACTION,
    "document": EventType.ACTION,
    "uncuff": EventType.ACTION,
    # Movement
    "walk": EventType.MOVEMENT,
    "run": EventType.MOVEMENT,
    "drive": EventType.MOVEMENT,
    "approach": EventType.MOVEMENT,
    "leave": EventType.MOVEMENT,
    "arrive": EventType.MOVEMENT,
    "enter": EventType.MOVEMENT,
    "exit": EventType.MOVEMENT,
    "flee": EventType.MOVEMENT,
    "jump": EventType.MOVEMENT,
    "come": EventType.MOVEMENT,
    # Verbal
    "say": EventType.VERBAL,
    "yell": EventType.VERBAL,
    "scream": EventType.VERBAL,
    "shout": EventType.VERBAL,
    "tell": EventType.VERBAL,
    "ask": EventType.VERBAL,
    "command": EventType.VERBAL,
    "order": EventType.VERBAL,
    # V7.4: Added more verbal and social actions
    "whisper": EventType.VERBAL,
    "laugh": EventType.VERBAL,
    "call": EventType.VERBAL,
    "threaten": EventType.VERBAL,
    "try": EventType.ACTION,  # Observable intent-to-act
}


# =============================================================================
# Entity Extractor
# =============================================================================


_TITLED_NAME = re.compile(
    r"\b(?:Officer|Deputy|Sergeant|Detective|Lieutenant|Captain|Constable|Trooper"
    r"|PO(?! Box)|(?:Sgt|Lt|Det|Capt|Cpl|Ofc|Insp)\.?)\s+"
    r"([A-Z][a-z]+(?:\s[A-Z][a-z]+)?)\b"
)


class SpacyEntityExtractor(EntityExtractor):
    """
    spaCy-based entity extraction.

    Extracts entities by analyzing:
    - Named entities (NER)
    - Pronouns (with resolution hints)
    - Noun phrases matching known patterns
    """

    @property
    def name(self) -> str:
        return "spacy_entity"

    def extract(self, text: str, existing_entities: list[Entity] | None = None) -> list[EntityExtractResult]:
        """
        Extract entities from text using spaCy.

        V4: Uses doc.ents for proper multi-token entity extraction.
        """
        nlp = get_nlp()
        doc = nlp(spell_out_badges(text))

        results = []
        processed_spans = set()  # Track processed character spans

        # =======================================================================
        # FIRST: Process spaCy NER entities (multi-token aware)
        # =======================================================================
        for ent in doc.ents:
            if ent.label_ != "PERSON":
                continue

            # Track this span
            span_key = (ent.start_char, ent.end_char)
            processed_spans.add(span_key)

            ent_text = ent.text.strip()
            ent_lower = ent_text.lower()
            mention = (ent.start_char, ent.end_char, ent_text)

            # Classify role based on context around the entity
            role = EntityRole.UNKNOWN
            context_start = max(0, ent.start_char - 50)
            context = text[context_start:ent.start_char].lower()

            # Check for role indicators in preceding context
            if "dr." in context or "doctor" in context or "nurse" in context:
                role = EntityRole.UNKNOWN  # p32 sets MEDICAL_PROVIDER from the title
            elif "attorney" in context or "lawyer" in context:
                role = EntityRole.UNKNOWN  # p32 sets LEGAL_COUNSEL from the title
            elif "sergeant" in ent_lower or "sgt" in ent_lower:
                role = EntityRole.AUTHORITY
            elif "officer" in ent_lower or "deputy" in ent_lower:
                role = EntityRole.AUTHORITY
            elif "detective" in ent_lower:
                role = EntityRole.AUTHORITY

            results.append(EntityExtractResult(
                label=ent_text,
                type=EntityType.PERSON,
                role=role,
                confidence=0.80,
                mentions=[mention],
                is_new=True,
            ))

        # =======================================================================
        # SECOND: Process pronouns and special tokens (not covered by NER)
        # =======================================================================
        for token in doc:
            # Skip if already processed as part of an entity span
            (token.idx, token.idx + len(token.text))
            if any(s[0] <= token.idx < s[1] for s in processed_spans):
                continue

            if token.pos_ not in ("PRON", "PROPN", "NOUN"):
                continue

            text_lower = token.text.lower()
            mention = (token.idx, token.idx + len(token.text), token.text)

            # Check for reporter pronouns
            if text_lower in REPORTER_PRONOUNS:
                results.append(EntityExtractResult(
                    label="Reporter",
                    type=EntityType.PERSON,
                    role=EntityRole.REPORTER,
                    confidence=0.95,
                    mentions=[mention],
                    is_new=False,  # Reporter always exists
                ))

            # Check for resolvable pronouns
            elif text_lower in RESOLVABLE_PRONOUNS:
                # Mark as needing resolution
                results.append(EntityExtractResult(
                    label="Individual (Unidentified)",
                    type=EntityType.PERSON,
                    role=EntityRole.SUBJECT,
                    confidence=0.6,
                    mentions=[mention],
                    is_new=True,
                ))

            # Check for authority titles
            elif text_lower in AUTHORITY_TITLES:
                results.append(EntityExtractResult(
                    label=token.text,
                    type=EntityType.PERSON,
                    role=EntityRole.AUTHORITY,
                    confidence=0.85,
                    mentions=[mention],
                    is_new=True,
                ))

            # Check for generic subjects
            elif text_lower in GENERIC_SUBJECTS:
                results.append(EntityExtractResult(
                    label=token.text,
                    type=EntityType.PERSON,
                    role=EntityRole.SUBJECT,
                    confidence=0.80,
                    mentions=[mention],
                    is_new=True,
                ))

        # =======================================================================
        # THIRD: V4 Pattern-based extraction for compound names spaCy misses
        # =======================================================================
        # Handle patterns like "Officers Jenkins and Rodriguez"
        # Pattern: "Officer(s) Name and Name"
        compound_pattern = r'\b(?:Officer|Officers|Deputy|Deputies|Detective|Detectives)\s+([A-Z][a-z]+)\s+and\s+([A-Z][a-z]+)\b'
        for match in re.finditer(compound_pattern, text):
            name1, name2 = match.group(1), match.group(2)

            # Check if these names are already extracted
            existing_labels = {r.label.lower() for r in results if r.label}

            # Add Officer Name1 if not exists
            if f"officer {name1.lower()}" not in existing_labels and name1.lower() not in existing_labels:
                results.append(EntityExtractResult(
                    label=f"Officer {name1}",
                    type=EntityType.PERSON,
                    role=EntityRole.AUTHORITY,
                    confidence=0.85,
                    mentions=[(match.start(1), match.end(1), name1)],
                    is_new=True,
                ))

            # Add Officer Name2 if not exists (this is the one spaCy typically misses)
            if f"officer {name2.lower()}" not in existing_labels and name2.lower() not in existing_labels:
                results.append(EntityExtractResult(
                    label=f"Officer {name2}",
                    type=EntityType.PERSON,
                    role=EntityRole.AUTHORITY,
                    confidence=0.85,
                    mentions=[(match.start(2), match.end(2), name2)],
                    is_new=True,
                ))

        # "Officer Trent", "my friend Jamal Price": the words before the name say
        # that it is a person, also where the model does not recognize the name
        named = [
            (m.start(1), m.end(1), m.group(), EntityRole.AUTHORITY)
            for m in _TITLED_NAME.finditer(text)
        ] + [(r.start, r.end, r.name, EntityRole.UNKNOWN) for r in find_relations(text)]
        for start, end, label, role in named:
            known = {r.label.lower() for r in results if r.label}
            if label.lower() in known or any(
                s < end and start < e for s, e in processed_spans
            ):
                continue
            results.append(EntityExtractResult(
                label=label,
                type=EntityType.PERSON,
                role=role,
                confidence=0.85,
                mentions=[(start, end, text[start:end])],
                is_new=True,
            ))

        return results


# =============================================================================
# Event Extractor
# =============================================================================

# Words that mark a subject as a date rather than an actor. spaCy's parser
# occasionally attaches a leading date to the verb as nsubj ("On January 8th,
# 2025 the heater broke" -> "2025" as subject); such a subject is never an actor.
_DATE_WORDS = {
    "january", "february", "march", "april", "may", "june", "july", "august",
    "september", "october", "november", "december", "monday", "tuesday",
    "wednesday", "thursday", "friday", "saturday", "sunday", "noon", "midnight",
    "morning", "afternoon", "evening", "night", "today", "tomorrow", "yesterday",
}


# Words that mark a subject as a date rather than an actor. spaCy's parser
# occasionally attaches a leading date to the verb as nsubj ("On January 8th,
# 2025 the heater broke" -> "2025" as subject); such a subject is never an actor.
_DATE_WORDS = {
    "january", "february", "march", "april", "may", "june", "july", "august",
    "september", "october", "november", "december", "monday", "tuesday",
    "wednesday", "thursday", "friday", "saturday", "sunday", "noon", "midnight",
    "morning", "afternoon", "evening", "night", "today", "tomorrow", "yesterday",
}


class SpacyEventExtractor(EventExtractor):
    """
    spaCy-based event extraction.

    V4: Enhanced extraction with:
    - Fuller description from verb subtree
    - Better actor/target detection
    - Filtering for quality events
    """

    @property
    def name(self) -> str:
        return "spacy_event"

    def extract(self, text: str, spans: list[SpanTagResult] | None = None) -> list[EventExtractResult]:
        """
        Extract events from text using spaCy dependency parsing.

        V4.2: Use VERBATIM text extraction instead of reconstruction.
        The key insight: use token.subtree to get the exact text span
        rather than reconstructing from dependency tree parts.

        This preserves:
        - Negations ("didn't", "won't")
        - Auxiliaries ("was", "were", "had been")
        - Word order
        - All connecting words
        """
        nlp = get_nlp()
        doc = nlp(spell_out_badges(text))

        results = []
        processed_verbs = set()

        quotes = find_quotes(straighten_quotes(text))

        for token in doc:
            if token.pos_ != "VERB":
                continue

            # Skip if already processed
            if token.i in processed_verbs:
                continue
            processed_verbs.add(token.i)

            # Skip verbs inside quoted speech
            if any(start <= token.idx < end for start, end in quotes):
                continue

            # Skip ALL_CAPS verbs
            if token.text.isupper() and len(token.text) > 1:
                continue

            lemma = token.lemma_.lower()

            # Skip auxiliary and helper verbs
            if lemma in {"be", "have", "do", "will", "would", "could", "should",
                         "can", "may", "might", "must", "don't", "dare"}:
                continue

            # Only process ROOT or main clause verbs
            # V7.4: Added 'conj' to capture compound verbs like "grabbed and twisted"
            if token.dep_ not in ("ROOT", "relcl", "advcl", "ccomp", "xcomp", "conj"):
                continue

            if is_job_title_misparse(token):
                continue

            # V4.2: Get VERBATIM text from subtree instead of reconstruction
            subtree = list(token.subtree)
            if not subtree:
                continue

            # Get the span of text covered by the verb's subtree
            start_char = min(t.idx for t in subtree)
            end_char = max(t.idx + len(t.text) for t in subtree)

            # Extract verbatim text
            description = text[start_char:end_char].strip()

            # Clean up: remove trailing punctuation except for quoted text
            if description and description[-1] in '.!?,;:':
                description = description[:-1].strip()

            # Quality filter
            if len(description) < 10:
                continue
            words = description.split()
            if len(words) < 3:
                continue

            # Determine event type
            event_type = VERB_TYPE_MAP.get(lemma, EventType.ACTION)

            # V5: Extract actor with FULL noun phrase (not just head noun)
            # V7.4: For conj verbs, inherit actor from head verb
            # V10: subject() picks the NEAREST subject, because a leading date
            # is often misparsed as one: "On January 8th, 2025 the heater broke"
            # gave actor "2025" (NUM inside a DATE entity) while "the heater"
            # was the real subject. A date/number subject is never an actor.
            nsubj = subject(token)
            if nsubj is not None and (
                nsubj.ent_type_ == "DATE"
                or nsubj.lower_ in _DATE_WORDS
                # A bare number is a date misparse ("2025 the heater broke");
                # "One of them" is a NUM too, but its of-PP makes it an actor.
                or (nsubj.pos_ == "NUM" and not any(c.dep_ == "prep" for c in nsubj.children))
            ):
                nsubj = None
            actor_mention = None
            actor = nsubj
            if nsubj:
                actor_mention = noun_phrase(nsubj)
            elif token.dep_ == "conj":
                # V7.4: Inherit actor from head verb (for "grabbed and twisted" patterns)
                head_verb = token.head
                if head_verb and head_verb.pos_ == "VERB":
                    head_nsubj = next((c for c in head_verb.children if c.dep_ in ("nsubj", "nsubjpass")), None)
                    if head_nsubj:
                        actor = head_nsubj
                        actor_mention = noun_phrase(head_nsubj)

            # V5: Extract action verb (may include particle)
            action_verb = token.lemma_
            prt = next((c for c in token.children if c.dep_ == "prt"), None)
            if prt:
                action_verb = f"{token.lemma_} {prt.text}"

            # V5: Extract target with full noun phrase
            dobj = direct_object(token)
            target_mention = None
            target = dobj
            if dobj:
                target_mention = noun_phrase(dobj)

            complement = None if target_mention else verb_complement(token)

            # "I was hit by Smith": the subject is who it was done to, not who did it
            if passive_auxiliaries(token):
                target_mention, target = actor_mention, actor
                actor = agent = passive_agent(token)
                actor_mention = noun_phrase(agent) if agent else None
                if dobj and target_mention:  # "I was given an injection": to whom and what
                    receiver = "me" if target_mention.lower() == "i" else target_mention
                    complement = f"{receiver} {noun_phrase(dobj)}"
                    target_mention = None

            # V5: Get source sentence for pronoun resolution
            source_sentence = token.sent.text.strip()

            # Confidence based on completeness
            confidence = 0.7
            if actor_mention and target_mention:
                confidence = 0.9
            elif actor_mention:
                confidence = 0.8

            factuality = assess_factuality(token)

            results.append(EventExtractResult(
                description=description,
                type=event_type,
                confidence=confidence,
                source_start=start_char,
                source_end=end_char,
                actor_mention=actor_mention,
                action_verb=action_verb,
                target_mention=target_mention,
                complement=complement,
                actor_start=actor.idx if actor is not None else None,
                target_start=target.idx if target is not None else None,
                source_sentence=source_sentence,
                factuality=factuality.value.value,
                factuality_cue=factuality.cue,
                certainty=certainty(factuality),
            ))

        return results


# =============================================================================
# Factory Functions
# =============================================================================

def get_entity_extractor() -> EntityExtractor:
    """Get the default entity extractor."""
    return SpacyEntityExtractor()


def get_event_extractor() -> EventExtractor:
    """Get the default event extractor."""
    return SpacyEventExtractor()
