"""
Pass 32 — Entity Extraction

Extracts and resolves entities (people, vehicles, objects) from the narrative.

This pass:
- Delegates NLP detection to EntityExtractor interface
- Handles pronoun resolution and ambiguity detection
- Links to identifiers from p30
- Stores span IDs (not text) in Entity.mentions per IR schema contract
- Does NOT directly access spaCy (that's the backend's job)
"""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from dataclasses import dataclass

from ntnrt.core.context import TransformContext
from ntnrt.core.ids import new_id
from ntnrt.core.logging import get_pass_logger
from ntnrt.ir.enums import EntityRole, EntityType, IdentifierType, Participation, UncertaintyType
from ntnrt.ir.people import People
from ntnrt.ir.schema_v0_1 import Entity, Identifier, SemanticSpan, UncertaintyMarker
from ntnrt.nlp.backends.spacy_backend import get_entity_extractor
from ntnrt.nlp.interfaces import EntityExtractor, EntityExtractResult
from ntnrt.nlp.people import owner_of_badge, settle
from ntnrt.nlp.proper_names import FIRST_NAMES
from ntnrt.nlp.referents import POLICE_NOUNS, are_two_people, introduced_as
from ntnrt.nlp.relations import find_relations
from ntnrt.nlp.spacy_loader import get_nlp
from ntnrt.nlp.things import find_named, not_people

PASS_NAME = "p32_extract_entities"
log = get_pass_logger(PASS_NAME)

# Default extractor (can be swapped for testing)
_extractor: EntityExtractor | None = None


def get_extractor() -> EntityExtractor:
    """Get the entity extractor instance."""
    global _extractor
    if _extractor is None:
        _extractor = get_entity_extractor()
    return _extractor


def set_extractor(extractor: EntityExtractor) -> None:
    """Set a custom extractor (for testing)."""
    global _extractor
    _extractor = extractor


def reset_extractor() -> None:
    """Reset to default extractor."""
    global _extractor
    _extractor = None


# -----------------------------------------------------------------------------
# Constants for Pass-Level Logic
# -----------------------------------------------------------------------------

# These are used for RESOLUTION logic, not NLP detection
# NLP detection patterns are in the backend
AUTHORITY_TITLES = {
    "officer", "deputy", "sergeant", "detective",
    "lieutenant", "chief", "sheriff", "trooper"
}

# =============================================================================
# V4: Entity Validation - Reject Invalid Extractions
# =============================================================================

# Bare titles - these are NOT entities, they're descriptors
# "Officer", "Detective" without a name should be rejected
BARE_TITLES = {
    "officer", "deputy", "sergeant", "detective", "lieutenant",
    "chief", "sheriff", "trooper", "captain", "commander", "constable",
    "dr", "dr.", "doctor", "nurse", "emt", "paramedic",
    "attorney", "lawyer", "counselor",
    "mr", "mr.", "mrs", "mrs.", "ms", "ms.", "miss",
    "sgt", "sgt.", "lt", "lt.", "capt", "capt.", "det", "det.", "cpl", "cpl.", "ofc", "ofc.", "po",
}

_RANKS = {
    "po": "officer", "p.o.": "officer", "ofc": "officer", "det": "detective", "sgt": "sergeant",
    "lt": "lieutenant", "capt": "captain", "cpl": "corporal", "insp": "inspector",
}

# "Disorderly Conduct", "Criminal Mischief": what somebody was charged with
CHARGES = {
    "conduct", "harassment", "assault", "battery", "larceny", "theft", "burglary", "robbery",
    "mischief", "trespass", "trespassing", "possession", "obstruction", "menacing", "endangerment",
}

STREET_WORDS = {
    "street", "road", "avenue", "ave", "boulevard", "blvd", "drive", "lane", "highway", "square",
}

# Bare roles - relationships, not named individuals
BARE_ROLES = {
    "partner", "passenger", "driver", "suspect", "victim",
    "witness", "bystander", "pedestrian", "manager", "supervisor",
    "coworker", "colleague", "employer", "employee",
    "neighbor", "friend", "family", "relative",
    "person", "individual", "someone", "man", "woman", "guy", "lady",
}

# Descriptors - characteristics, not named entities
BARE_DESCRIPTORS = {
    "male", "female", "white", "black", "hispanic", "asian",
    "tall", "short", "young", "old", "elderly",
    "bipolar", "schizophrenic", "autistic", "diabetic", "epileptic",
}

# Medical role patterns - to classify as MEDICAL_PROVIDER
MEDICAL_ROLE_PATTERNS = {"dr", "dr.", "doctor", "nurse", "emt", "paramedic", "therapist", "psychiatrist", "physician"}

# Legal role patterns - to classify as LEGAL_COUNSEL
LEGAL_ROLE_PATTERNS = {"attorney", "lawyer", "counselor", "counsel", "defender"}

# Investigator patterns - to classify as INVESTIGATOR
INVESTIGATOR_PATTERNS = {"detective", "investigator", "inspector"}

# Supervisor patterns - to classify as SUPERVISOR
SUPERVISOR_PATTERNS = {"sergeant", "lieutenant", "captain", "commander", "chief"}


def _is_valid_entity(label: str) -> tuple[bool, str]:
    """
    V4: Check if an extracted entity is valid.

    Returns (is_valid, entity_type) where entity_type is:
    - "named"       : Properly named entity (Officer Jenkins)
    - "contextual"  : Valid contextual reference (his partner, the manager)
    - "invalid"     : Should be rejected (bare title, badge number as name)

    Key insight: "partner", "manager" etc. ARE valid entity references
    when they refer to distinct people. They just don't have names.
    The problem is only when JUST a title ("Officer") is extracted alone.
    """
    if not label:
        return (False, "invalid")

    label_lower = label.lower().strip()
    words = label_lower.split()

    # ==========================================================================
    # REJECT: Pure numbers (badge numbers being extracted as person names)
    # ==========================================================================
    if label.isdigit() or label_lower.replace(" ", "").isdigit():
        return (False, "invalid")  # "4821" is not a person name

    # "RMP1234": a vehicle or a form
    if len(words) == 1 and any(c.isdigit() for c in label):
        return (False, "invalid")

    if len(words) > 1 and words[-1] in CHARGES:
        return (False, "invalid")

    # "Mill Road", "3rd Avenue"
    if len(words) > 1 and words[-1].rstrip(".") in STREET_WORDS:
        return (False, "invalid")

    # ==========================================================================
    # REJECT: Single-word bare titles without any name
    # ==========================================================================
    if len(words) == 1 and label_lower in BARE_TITLES:
        return (False, "invalid")  # "Officer" alone is not an entity

    # ==========================================================================
    # REJECT: Single-word descriptors that aren't people
    # ==========================================================================
    if len(words) == 1 and label_lower in BARE_DESCRIPTORS:
        return (False, "invalid")  # "male" is not an entity

    # ==========================================================================
    # ACCEPT as CONTEXTUAL: Role-based references (track as unidentified)
    # ==========================================================================
    # "partner", "manager", "driver" - these ARE references to real people
    # They just don't have names. Track them for coreference/ambiguity.
    if len(words) == 1 and label_lower in BARE_ROLES:
        return (True, "contextual")

    # "the partner", "his manager" - valid contextual references
    if len(words) == 2 and words[0] in {"the", "a", "an", "his", "her", "their", "my"}:
        if words[1] in BARE_ROLES or words[1] in BARE_TITLES:
            return (True, "contextual")

    # ==========================================================================
    # ACCEPT as NAMED: Everything else (proper names, titled names)
    # ==========================================================================
    return (True, "named")



def _spelled_out(label: str) -> str:
    """"sergeant cole" for "Sgt. Cole", so that one person is listed once."""
    rank, _, name = label.lower().partition(" ")
    full = _RANKS.get(rank) or _RANKS.get(rank.rstrip("."))
    return f"{full} {name}" if full and name else label.lower()


def _is_patrol_unit(label: str | None, source_text: str) -> bool:
    """"Sector George" is a patrol car, unless the narrative also names a George."""
    name = re.escape((label or "").strip(" .,"))
    mentions = len(re.findall(rf"\b{name}\b", source_text)) if name else 0
    return mentions > 0 and mentions == len(re.findall(rf"\b[Ss]ector {name}\b", source_text))


def _classify_role(label: str, current_role: EntityRole) -> EntityRole:
    """
    V4: Classify entity role based on title/context in the label.

    Upgrades generic AUTHORITY/WITNESS to specific roles where possible.
    """
    label_lower = _spelled_out(label)
    first_word = label_lower.split()[0] if label_lower.split() else ""

    # Medical providers
    if first_word in MEDICAL_ROLE_PATTERNS or "dr." in label_lower or "doctor" in label_lower:
        return EntityRole.MEDICAL_PROVIDER

    # Legal counsel
    if any(p in label_lower for p in LEGAL_ROLE_PATTERNS):
        return EntityRole.LEGAL_COUNSEL

    # Investigators (IA, detectives doing investigations)
    if first_word in INVESTIGATOR_PATTERNS or "internal affairs" in label_lower:
        return EntityRole.INVESTIGATOR

    # Supervisors
    if first_word in SUPERVISOR_PATTERNS:
        return EntityRole.SUPERVISOR

    # Subject officers (default for "Officer X" patterns)
    if first_word == "officer" or first_word == "deputy":
        return EntityRole.OFFICER

    # Keep current role if no upgrade found
    return current_role


def _link_badges_to_owners(ctx: TransformContext, entities: list[Entity], source_text: str) -> None:
    """Every badge belongs to one person at most, and only if the narrative says whose it is."""
    by_label = {e.label: e for e in entities if e.label and e.role != EntityRole.REPORTER}
    for badge in ctx.identifiers:
        if badge.type != IdentifierType.BADGE_NUMBER:
            continue
        owner = by_label.get(owner_of_badge(badge.value, source_text, list(by_label), ctx.people) or "")
        if owner and not owner.badge_number:
            owner.badge_number = badge.value


_OFFICER_TITLES = {"officer", "deputy", "sergeant", "detective", "lieutenant", "captain", "corporal",
                   "constable", "trooper", "inspector", "sheriff", "chief", "agent"}
_TITLE_WORDS = "|".join(sorted(
    (rf"{word}\.?" for word in _OFFICER_TITLES | set(_RANKS) | {"dr", "doctor", "nurse", "judge", "professor", "attorney"}
     if "." not in word),
    key=len, reverse=True,
))


def _add_titles(entities: list[Entity], text: str) -> None:
    """
    One label for one person: "Officer Maria Lopez", with the first title that the narrator gives.

    A bare surname can carry the title too ("Officer Lopez"), if only one person has that name.
    """
    people = [e for e in entities if e.label and e.label[0].isupper() and e.role != EntityRole.REPORTER]
    surnames = Counter((e.label or "").split()[-1] for e in people)
    for entity in people:
        name = entity.label or ""
        if re.match(rf"(?:{_TITLE_WORDS}|mr|mrs|ms|miss)\.?\s", name, re.IGNORECASE) or "(" in name:
            continue
        titles = _TITLE_WORDS if " " in name else rf"{_TITLE_WORDS}|(?:mr|mrs|ms)\.?|miss"  # "Mrs. Holm", if that is all
        forms = [name] + ([name.split()[-1]] if surnames[name.split()[-1]] == 1 else [])
        said = re.search(rf"\b({titles})[ ](?:{'|'.join(map(re.escape, forms))})\b", text, re.IGNORECASE)
        if said and said.group(1)[0].isupper():
            entity.label = f"{said.group(1)} {name}"
        elif apart := next(filter(None, (introduced_as(text, m.start()) for m in re.finditer(re.escape(name), text))), None):
            entity.label = f"{apart.capitalize()} {name}"
            if apart in POLICE_NOUNS and entity.role == EntityRole.UNKNOWN:
                entity.role = EntityRole.OFFICER
        elif entity.role == EntityRole.OFFICER:
            entity.label = f"Officer {name}"  # "Officers Lopez and Hanson"


def _split_couples(entities: list[Entity], text: str, ctx: TransformContext) -> None:
    """"Mr. Webb and Mrs. Webb" are two people, though both were read as "Webb"."""
    segments = {s.id: s.text for s in ctx.segments}
    spans = {s.id: s for s in ctx.spans}
    for said in re.finditer(r"\b(?:Mr|Mrs|Ms|Miss)\b\.?[ ]([A-Z][\w'’-]+)", text):
        name, surname = said.group(), said.group(1)
        namesakes = [e for e in entities if e.label and e.label.split()[-1] == surname and e.role != EntityRole.REPORTER]
        if not namesakes or not all(are_two_people(name, e.label or "") for e in namesakes):
            continue
        other = Entity(id=new_id("ent"), type=EntityType.PERSON, label=name, role=EntityRole.UNKNOWN,
                       participation=namesakes[0].participation)
        for entity in namesakes:
            for mention in list(entity.mentions):
                span = spans.get(mention)
                before = segments.get(span.segment_id, "")[: span.start_char].split() if span else []
                if before and are_two_people(f"{before[-1]} {surname}", entity.label or ""):
                    entity.mentions.remove(mention)
                    other.mentions.append(mention)
        entities.append(other)


def _has_title(label: str, noun: str) -> bool:
    title = label.split()[0].lower().strip(".") if label[:1].isupper() else ""
    title = {**_RANKS, "dr": "doctor"}.get(title, title)
    return title == noun or noun == "officer" and title in _OFFICER_TITLES


def _add_people_without_a_name(entities: list[Entity], people: People, text: str) -> None:
    """
    "The security guard" and "Reporter's brother", if they act.

    "The officer" after "Officer Lopez" is probably her. So somebody who was never
    introduced ("a guard", "his partner") counts only if nobody has a name. And "a
    sergeant arrived. Sergeant Cole asked ..." is often one sergeant, so that he has
    no second line.
    """
    known = {e.label for e in entities}
    relations = {e.relation for e in entities if e.relation}
    named = any(e.label and e.label[0].isupper() and e.role != EntityRole.REPORTER for e in entities)
    for person in people.unnamed.values():
        mine = person.label.startswith("Reporter's ")
        if person.label in known or (mine and person.noun in relations) or not (mine or person.introduced or not named):
            continue
        if any(
            _has_title(e.label or "", person.noun) and text.find((e.label or "").split()[-1]) > person.first for e in entities
        ):
            continue
        entities.append(Entity(
            id=new_id("ent"), type=EntityType.PERSON, label=person.label,
            role=EntityRole.OFFICER if person.noun in POLICE_NOUNS else EntityRole.UNKNOWN,
            of=person.owner, participation=Participation.INCIDENT,
        ))


def _mark_open_pronouns(ctx: TransformContext) -> None:
    """A "he" that fits several people is a question for the reader, not for a guess."""
    for number, segment in enumerate(ctx.segments):
        start = ctx.people.starts[number]
        for position, people in ctx.people.open.items():
            if not start <= position < start + len(segment.text):
                continue
            word = re.match(r"\w+", segment.text[position - start:])
            if word is None:
                continue
            ctx.uncertainty.append(UncertaintyMarker(
                id=new_id("unc"), type=UncertaintyType.AMBIGUOUS_REFERENCE, text=word.group(),
                description=f"Ambiguous pronoun '{word.group()}' could refer to: {', '.join(people[:3])}",
                affected_ids=[segment.id], source=PASS_NAME,
            ))


def _attach_mentions(entities: list[Entity], ctx: TransformContext) -> None:
    """Record each "he" and each "the guard" with the person it stands for. An open one stays with nobody."""
    by_label = {e.label: e for e in entities}
    for number, segment in enumerate(ctx.segments):
        for match in re.finditer(r"[\w'’-]+", segment.text):
            owner = by_label.get(ctx.people.at(number, match.start()) or "")
            is_name = owner is not None and owner.label not in ctx.people.unnamed
            if owner is None or is_name and match.group().lower() not in {"he", "him", "his", "she", "her"}:
                continue
            span = _find_overlapping_span(
                segment.id, match.start(), match.end(), {segment.id: [s for s in ctx.spans if s.segment_id == segment.id]}
            )
            mention = span.id if span else f"text:{match.group()}"
            if mention not in owner.mentions:
                owner.mentions.append(mention)


_STANDS_FOR_SOMEBODY = {"he", "him", "his", "she", "her", "hers", "they", "them", "their", "who", "whom", "whose"}


def _find_where_named(entities: list[Entity], ctx: TransformContext) -> None:
    """
    The sentences that name each person, or that say "the guard".

    A "he" does not count: whom it stands for is our reading, not the narrator's word. Nobody
    names the Reporter: every "I" does. "Marsh" alone counts for both people called Marsh.
    """
    places = [find_named(get_nlp()(segment.text)) for segment in ctx.segments]
    for entity in entities:
        if not entity.label or entity.role == EntityRole.REPORTER:
            continue
        entity.named_in = [
            segment.id for number, segment in enumerate(ctx.segments)
            if any(
                match.group(1).lower() not in _STANDS_FOR_SOMEBODY
                and ctx.people.at(number, match.start()) == entity.label
                for match in re.finditer(r"([\w-]+(?:['’](?!s\b|d\b|ll\b)[\w-]+)*)", segment.text)
            ) or _is_named(entity.label, segment.text, [(p.start, p.end) for p in places[number]])
        ]


def _is_named(label: str, sentence: str, places: list[tuple[int, int]]) -> bool:
    """Whether a part of this name stands there, and not as a part of a place or of somebody else's name."""
    if label[0].islower() and " " in label or label.startswith("Reporter's "):
        return False  # "The guard"
    titles = rf"(?:{_TITLE_WORDS}|mr|mrs|ms|miss)\.?"
    names = [w for w in label.split() if len(w) > 1 and w[0].isalpha() and not re.fullmatch(titles, w, re.IGNORECASE)]
    names = names or label.split()[-1:]
    for name in dict.fromkeys(names):
        for match in re.finditer(rf"(?<!\w){re.escape(name)}(?!\w)", sentence):
            if any(start < match.end() and match.start() < end for start, end in places):
                continue
            before, after = sentence[: match.start()].split(), re.match(r"[ ]([^\W\d_][\w'’-]*)", sentence[match.end():])
            previous = before[-1] if before else ""
            if name == names[-1]:
                # "Laura Marsh" is not Daniel Marsh, nor is "Mrs. Webb" Mr. Webb
                if previous not in names and previous.lower() in FIRST_NAMES or are_two_people(f"{previous} {name}", label):
                    continue
            elif after and after.group(1)[0].isupper() and re.sub(r"['’]s$", "", after.group(1)) not in names:
                continue
            return True
    return False


@dataclass
class MentionLocation:
    """Temporary storage for mention location before span ID resolution."""
    segment_id: str
    start_char: int
    end_char: int
    text: str


# -----------------------------------------------------------------------------
# Pass Implementation
# -----------------------------------------------------------------------------


def extract_entities(ctx: TransformContext) -> TransformContext:
    """
    Extract entities using the EntityExtractor interface.

    This pass:
    1. Uses EntityExtractor to get raw extraction results
    2. Handles pronoun resolution and ambiguity detection
    3. Links to identifiers from p30
    4. Creates Entity IR objects with proper span IDs
    """
    extractor = get_extractor()

    # Initialize canonical entities
    entities: list[Entity] = []
    pending_mentions: dict[str, list[MentionLocation]] = defaultdict(list)

    # Always exists: Reporter
    reporter = Entity(
        id=new_id("ent"),
        type=EntityType.PERSON,
        role=EntityRole.REPORTER,
        label="Reporter",
        mentions=[]
    )
    entities.append(reporter)

    # Seed from Identifiers (p30)
    _seed_from_identifiers(ctx.identifiers, entities)

    # Track recently mentioned entities for resolution
    recent_entities: list[Entity] = []

    # Process each segment using the interface
    for segment in ctx.segments:
        # Use the interface - not direct spaCy
        extraction_results = extractor.extract(segment.text)

        # Process each extraction result
        for result in extraction_results:
            entity = _process_extraction_result(
                result=result,
                segment_id=segment.id,
                reporter=reporter,
                entities=entities,
                recent_entities=recent_entities,
                pending_mentions=pending_mentions,
                ctx=ctx,
            )

            if entity and entity not in recent_entities:
                recent_entities.append(entity)
                if len(recent_entities) > 5:
                    recent_entities.pop(0)

    # Resolve mention locations to span IDs
    _resolve_mentions_to_spans(entities, pending_mentions, ctx.spans)

    # V4: Deduplicate entities - remove token fragments and duplicates
    entities = _deduplicate_entities(entities)

    # V4: Refine roles based on context in source text
    source_text = " ".join(seg.text for seg in ctx.segments)
    no_people = not_people(source_text, [e.label for e in entities if e.label and e.role != EntityRole.REPORTER])
    entities = [
        e for e in entities if not _is_patrol_unit(e.label, source_text)
        and (e.role == EntityRole.REPORTER or e.label not in no_people)
    ]
    entities = _refine_entity_roles(entities, source_text)

    _add_titles(entities, source_text)
    _split_couples(entities, source_text, ctx)
    ctx.entities = entities
    ctx.people = People()
    settle(ctx)
    _add_people_without_a_name(entities, ctx.people, source_text)
    _attach_mentions(entities, ctx)
    _find_where_named(entities, ctx)
    _link_badges_to_owners(ctx, entities, source_text)
    _mark_open_pronouns(ctx)

    # V7 / Stage 0: Populate Entity classification fields
    _populate_entity_classification_fields(entities)

    ctx.entities = entities

    # Count by role
    role_counts: dict[str, int] = {}
    for ent in entities:
        role_counts[ent.role.value] = role_counts.get(ent.role.value, 0) + 1

    log.info("extracted",
        total_entities=len(entities),
        backend=extractor.name,
        **role_counts,
    )

    ctx.add_trace(
        pass_name=PASS_NAME,
        action="extracted_entities",
        after=f"{len(entities)} entities extracted (via {extractor.name})",
    )

    return ctx


def _normalize_entity_label(label: str) -> str:
    """
    V4: Normalize entity labels to fix common spaCy extraction issues.

    Fixes:
    - "Officers Jenkins" -> "Officer Jenkins" (plural to singular)
    - "Sergeants Williams" -> "Sergeant Williams"
    """
    if not label:
        return label
    label = re.sub(r"['’]s?$", "", label)  # "Ruth Steinman's case number"

    # Plural title corrections
    plural_corrections = {
        "Officers ": "Officer ",
        "Sergeants ": "Sergeant ",
        "Deputies ": "Deputy ",
        "Detectives ": "Detective ",
        "Lieutenants ": "Lieutenant ",
    }

    for plural, singular in plural_corrections.items():
        if label.startswith(plural):
            corrected = singular + label[len(plural):]
            log.debug(
                "normalized_entity_label",
                original=label,
                corrected=corrected,
            )
            return corrected

    return label


def _deduplicate_entities(entities: list[Entity]) -> list[Entity]:
    """
    V4: Remove duplicate and fragment entities.

    This function:
    1. Normalizes labels (e.g., "Officers Jenkins" -> "Officer Jenkins")
    2. Removes single-token entities that are substrings of multi-token entities
       (e.g., removes "Sarah" and "Mitchell" when "Sarah Mitchell" exists)
    3. Removes exact label duplicates (keeps first occurrence)
    4. Keeps Reporter entity regardless
    """
    if not entities:
        return entities

    # V4: Normalize labels first
    for ent in entities:
        if ent.label:
            ent.label = _normalize_entity_label(ent.label)

    # Build set of multi-word labels (normalized)
    multi_word_labels = set()
    for ent in entities:
        if ent.label and len(ent.label.split()) > 1:
            multi_word_labels.add(ent.label.lower())

    # "Officer Hanson" is "Greg Hanson", if only one Hanson has a first name
    def full_form(label: str) -> Entity | None:
        first, _, rest = label.lower().partition(" ")
        if first not in BARE_TITLES or not rest or " " in rest:
            return None
        full = {
            e.label.lower(): e for e in reversed(entities)
            if e.label and e.label.lower().split()[-1:] == [rest]
            and len([w for w in e.label.lower().split() if w not in BARE_TITLES]) > 1
        }
        return next(iter(full.values())) if len(full) == 1 else None

    # Check if a single word is a substring of any multi-word label
    def is_fragment(label: str) -> bool:
        if not label:
            return False
        label_lower = label.lower().strip()
        words = label_lower.split()
        if len(words) > 1:
            return False  # Multi-word labels are not fragments

        # Check if this single word appears in any multi-word label
        for multi in multi_word_labels:
            multi_words = multi.split()
            if label_lower in multi_words:
                return True
        return False

    # Track seen labels for exact duplicate removal
    seen_labels: dict[str, Entity] = {}
    result = []
    fragment_count = 0
    duplicate_count = 0

    for ent in entities:
        # Always keep Reporter
        if ent.role == EntityRole.REPORTER:
            result.append(ent)
            seen_labels[ent.label.lower() if ent.label else "reporter"] = ent
            continue

        # Check for fragment
        if ent.label and is_fragment(ent.label):
            fragment_count += 1
            log.debug(
                "removed_fragment_entity",
                label=ent.label,
                reason="single_token_in_multiword_entity",
            )
            continue

        full = full_form(ent.label) if ent.label else None
        if full:
            full.mentions += [m for m in ent.mentions if m not in full.mentions]
            fragment_count += 1
            continue

        # Check for exact duplicate
        label_key = _spelled_out(ent.label) if ent.label else ""
        if label_key in seen_labels:
            first = seen_labels[label_key]
            first.mentions += [m for m in ent.mentions if m not in first.mentions]
            duplicate_count += 1
            log.debug(
                "removed_duplicate_entity",
                label=ent.label,
            )
            continue

        seen_labels[label_key] = ent
        result.append(ent)

    if fragment_count or duplicate_count:
        log.info(
            "v4_entity_dedup",
            fragments_removed=fragment_count,
            duplicates_removed=duplicate_count,
            before=len(entities),
            after=len(result),
        )

    return result


def _refine_entity_roles(entities: list[Entity], source_text: str) -> list[Entity]:
    """
    V4: Refine entity roles based on context in source text.

    Scans the source text for professional role indicators near entity names:
    - "Dr. Amanda Foster" → MEDICAL_PROVIDER
    - "attorney Jennifer Walsh" → LEGAL_COUNSEL
    - "my therapist, Michael Thompson" → MEDICAL_PROVIDER
    - "Detective Sarah Monroe" → INVESTIGATOR
    """
    source_lower = source_text.lower()

    # Role patterns to search for near entity names
    role_patterns: dict[EntityRole, list[str]] = {
        EntityRole.MEDICAL_PROVIDER: [
            r"dr\.?\s+{name}",
            r"doctor\s+{name}",
            r"nurse\s+{name}",
            r"therapist[,\s]+(?:\w+\s+)?{name}",
            r"therapist[,\s]+{name}",
            r"physician\s+{name}",
            r"emt\s+{name}",
            r"paramedic\s+{name}",
            r"my\s+therapist[,\s]+{name}",
            r"treated\s+by\s+(?:dr\.?\s+)?{name}",
        ],
        EntityRole.LEGAL_COUNSEL: [
            r"attorney[,\s]+{name}",
            r"lawyer[,\s]+{name}",
            r"my\s+attorney[,\s]+{name}",
            r"counselor\s+{name}",
        ],
        EntityRole.INVESTIGATOR: [
            r"detective\s+{name}",
            r"internal\s+affairs[,\s]+{name}",
            r"investigator\s+{name}",
        ],
        EntityRole.SUPERVISOR: [
            r"sergeant\s+{name}",
            r"sgt\.?\s+{name}",
            r"lieutenant\s+{name}",
            r"captain\s+{name}",
        ],
        EntityRole.OFFICER: [
            r"officer\s+{name}",
            r"deputy\s+{name}",
        ],
        # V5: Workplace contacts - mentioned for verification, not incident
        EntityRole.WORKPLACE_CONTACT: [
            r"my\s+manager\s+{name}",
            r"manager\s+{name}",
            r"my\s+boss\s+{name}",
            r"coworker\s+{name}",
            r"colleague\s+{name}",
            r"supervisor\s+{name}",  # Workplace supervisor, not police
            r"call\s+my\s+\w+\s+{name}\s+to\s+verify",
        ],
        # Only where the narrator uses the word. Being named is not witnessing.
        EntityRole.WITNESS: [
            r"\b(?:witness|bystander|onlooker)(?:es|s)?,?\s+(?:named\s+|called\s+)?{name}",
            r"{name},?\s+(?:is\s+|was\s+)?(?:a|an|another|the|my)\s+(?:\w+\s+)?"
            r"(?:witness|bystander|onlooker)\b",
        ],
    }

    # Title prefixes that indicate roles (for labels that already have them)
    title_role_map: dict[str, EntityRole] = {
        "officer ": EntityRole.OFFICER,
        "deputy ": EntityRole.OFFICER,
        "sergeant ": EntityRole.SUPERVISOR,
        "sgt. ": EntityRole.SUPERVISOR,
        "detective ": EntityRole.INVESTIGATOR,
        "dr. ": EntityRole.MEDICAL_PROVIDER,
        "dr ": EntityRole.MEDICAL_PROVIDER,
    }

    refined_count = 0

    for ent in entities:
        if not ent.label:
            continue

        # Skip Reporter
        if ent.role == EntityRole.REPORTER:
            continue

        label_lower = ent.label.lower()

        old_role: EntityRole = ent.role
        # First check: Does the label itself start with a title?
        for title, role in title_role_map.items():
            if label_lower.startswith(title):
                if ent.role != role:
                    old_role = ent.role
                    ent.role = role
                    refined_count += 1
                    log.debug(
                        "refined_role_from_label",
                        label=ent.label,
                        old_role=old_role.value,
                        new_role=role.value,
                    )
                break
        else:
            # Second check: Search for role patterns in source text
            import re
            name_escaped = re.escape(label_lower)

            # Check each role pattern
            for role, patterns in role_patterns.items():
                if ent.role == role:
                    continue  # Already has this role

                found = False
                for pattern_template in patterns:
                    pattern = pattern_template.format(name=name_escaped)
                    if re.search(pattern, source_lower):
                        old_role = ent.role
                        ent.role = role
                        refined_count += 1
                        log.debug(
                            "refined_entity_role",
                            label=ent.label,
                            old_role=old_role.value,
                            new_role=role.value,
                            pattern=pattern_template,
                        )
                        found = True
                        break

                if found:
                    break


    for relation in find_relations(source_text):
        for ent in entities:
            if ent.label and ent.label.lower() == relation.name.lower():
                ent.relation = relation.relation

    if refined_count:
        log.info(
            "v4_role_refinement",
            entities_refined=refined_count,
        )

    return entities


# =============================================================================
# V7 / Stage 0: Entity Classification Field Population
# =============================================================================

# Gender inference patterns
MALE_TITLES = {"mr", "mr.", "sir", "gentleman", "man", "guy", "dude", "boy", "father", "dad", "husband", "brother", "son"}
FEMALE_TITLES = {"mrs", "mrs.", "ms", "ms.", "miss", "ma'am", "madam", "lady", "woman", "girl", "mother", "mom", "wife", "sister", "daughter"}
MALE_FIRST_NAMES = {"james", "john", "michael", "david", "william", "robert", "joseph", "charles", "thomas", "daniel", "matthew", "anthony", "mark", "steven", "paul", "andrew", "joshua", "kevin", "brian", "ryan", "eric", "jason", "jose", "juan"}
FEMALE_FIRST_NAMES = {"mary", "jennifer", "linda", "elizabeth", "susan", "jessica", "sarah", "karen", "nancy", "lisa", "margaret", "betty", "sandra", "ashley", "dorothy", "kimberly", "emily", "donna", "michelle", "carol", "amanda", "melissa", "deborah", "stephanie", "rebecca", "laura", "helen", "sharon", "cynthia", "angela", "maria", "anna", "ruth", "brenda", "pamela", "nicole", "kathleen", "samantha"}


def _populate_entity_classification_fields(entities: list[Entity]) -> None:
    """
    V7 / Stage 0: Populate Entity classification fields.

    This function sets the classification fields defined in schema_v0_1.py:
    - is_valid_actor, invalid_actor_reason
    - is_named, is_named_confidence, name_detection_source
    - gender, gender_confidence, gender_source
    - domain_role, domain_role_confidence

    This was planned for Stage 0 to enable Stage 2 selection.
    """
    classified_count = 0

    for entity in entities:
        # Skip if no label
        if not entity.label:
            continue

        label_lower = entity.label.lower().strip()
        words = label_lower.split()
        first_word = words[0] if words else ""

        # =====================================================================
        # 1. is_valid_actor: Can this entity serve as an actor in events?
        # =====================================================================
        is_valid, category = _is_valid_entity(entity.label)
        entity.is_valid_actor = is_valid
        if not is_valid:
            entity.invalid_actor_reason = "bare_title_number_or_descriptor"
        elif category == "contextual":
            entity.invalid_actor_reason = "contextual_reference"

        # =====================================================================
        # 2. is_named: Does this entity have a proper name?
        # =====================================================================
        # Check for titled name pattern: "Officer Jenkins", "Dr. Smith"
        if len(words) >= 2 and first_word in BARE_TITLES:
            # Has title + more (likely a name)
            entity.is_named = True
            entity.is_named_confidence = 0.85
            entity.name_detection_source = "title_pattern"
        elif category == "contextual":
            # Contextual references are not named
            entity.is_named = False
            entity.is_named_confidence = 0.9
            entity.name_detection_source = "contextual"
        elif entity.label == "Reporter":
            # Reporter is named but special
            entity.is_named = False
            entity.is_named_confidence = 0.95
            entity.name_detection_source = "special_reporter"
        elif entity.label == "Individual (Unidentified)":
            entity.is_named = False
            entity.is_named_confidence = 0.95
            entity.name_detection_source = "unresolved_pronoun"
        else:
            # Check if looks like a proper name (capitalized, no bare title)
            has_capital = any(c.isupper() for c in entity.label)
            not_bare_title = first_word not in BARE_TITLES
            if has_capital and not_bare_title:
                entity.is_named = True
                entity.is_named_confidence = 0.7
                entity.name_detection_source = "spacy_ner"
            else:
                entity.is_named = False
                entity.is_named_confidence = 0.6
                entity.name_detection_source = "unknown"

        # =====================================================================
        # 3. gender: Infer gender for pronoun resolution
        # =====================================================================
        gender_detected = None
        gender_confidence = 0.0
        gender_source = None

        # Check titles
        if first_word in MALE_TITLES:
            gender_detected = "male"
            gender_confidence = 0.9
            gender_source = "title"
        elif first_word in FEMALE_TITLES:
            gender_detected = "female"
            gender_confidence = 0.9
            gender_source = "title"
        else:
            # Check first names (after title if present)
            name_word = words[1] if len(words) >= 2 and first_word in BARE_TITLES else first_word
            name_word_lower = name_word.lower()

            if name_word_lower in MALE_FIRST_NAMES:
                gender_detected = "male"
                gender_confidence = 0.75
                gender_source = "first_name"
            elif name_word_lower in FEMALE_FIRST_NAMES:
                gender_detected = "female"
                gender_confidence = 0.75
                gender_source = "first_name"

        if gender_detected:
            entity.gender = gender_detected
            entity.gender_confidence = gender_confidence
            entity.gender_source = gender_source

        # =====================================================================
        # 4. domain_role: Map EntityRole to domain-specific role string
        # =====================================================================
        role_map = {
            EntityRole.OFFICER: ("officer", 0.9),
            EntityRole.SUPERVISOR: ("supervisor_officer", 0.9),
            EntityRole.INVESTIGATOR: ("investigator", 0.9),
            EntityRole.MEDICAL_PROVIDER: ("medical_provider", 0.9),
            EntityRole.LEGAL_COUNSEL: ("legal_counsel", 0.9),
            EntityRole.REPORTER: ("reporter", 0.95),
            EntityRole.WITNESS: ("witness", 0.8),
            EntityRole.WITNESS_CIVILIAN: ("witness_civilian", 0.85),
            EntityRole.WITNESS_OFFICIAL: ("witness_official", 0.85),
            EntityRole.WORKPLACE_CONTACT: ("workplace_contact", 0.8),
        }

        if entity.role in role_map:
            entity.domain_role, entity.domain_role_confidence = role_map[entity.role]
            classified_count += 1

    if classified_count:
        log.info(
            "v7_entity_classification",
            entities_classified=classified_count,
            total_entities=len(entities),
        )


def _seed_from_identifiers(
    identifiers: list[Identifier],
    entities: list[Entity]
) -> dict[str, Entity]:
    """
    Create entities from identifiers extracted in p30.

    V4: Badge numbers should NOT become standalone entities.
    They should be attached to the officers they identify.
    """
    identifier_map: dict[str, Entity] = {}

    for ident in identifiers:
        # V4: Only create entities from NAMES, not badge numbers
        # Badge numbers should be attached to officers, not become entities
        if ident.type == IdentifierType.NAME:
            # Check if this looks like a proper name (not just a number)
            is_valid, category = _is_valid_entity(ident.value)
            if not is_valid:
                log.debug(
                    "skipping_invalid_identifier_entity",
                    pass_name=PASS_NAME,
                    value=ident.value,
                    reason="failed_validation",
                )
                continue

            is_authority = any(t in ident.value.lower() for t in AUTHORITY_TITLES)
            role = EntityRole.AUTHORITY if is_authority else EntityRole.UNKNOWN

            # Apply V4 role classification
            role = _classify_role(ident.value, role)

            # Check for existing entity with same label
            existing = next((e for e in entities if e.label == ident.value), None)

            if existing:
                ent = existing
            else:
                ent = Entity(
                    id=new_id("ent"),
                    type=EntityType.PERSON,
                    role=role,
                    label=ident.value,
                    mentions=[]
                )
                entities.append(ent)

            identifier_map[ident.id] = ent

        # V4: Badge numbers are identifiers, not entities
        # They will be linked to officers during entity extraction
        elif ident.type in (IdentifierType.BADGE_NUMBER, IdentifierType.EMPLOYEE_ID):
            log.debug(
                "badge_number_skipped",
                pass_name=PASS_NAME,
                value=ident.value,
                note="Badge numbers attach to officers, not standalone entities",
            )

    return identifier_map


def _process_extraction_result(
    result: EntityExtractResult,
    segment_id: str,
    reporter: Entity,
    entities: list[Entity],
    recent_entities: list[Entity],
    pending_mentions: dict[str, list[MentionLocation]],
    ctx: TransformContext,
) -> Entity | None:
    """
    Process a single extraction result from the backend.

    Handles:
    - V4: Validation to reject bare titles/roles/descriptors
    - V4: Role classification for proper taxonomy
    - Reporter linking
    - Pronoun resolution with ambiguity detection
    - Entity creation or matching
    """
    match_entity = None

    # ==========================================================================
    # V4: Validate entity before processing
    # ==========================================================================
    is_valid = True
    entity_category = "named"

    if result.label:
        is_valid, entity_category = _is_valid_entity(result.label)

        if not is_valid:
            log.debug(
                "rejected_invalid_entity",
                pass_name=PASS_NAME,
                label=result.label,
                reason="bare_title_number_or_descriptor",
            )
            return None  # Skip this extraction

    # ==========================================================================
    # V4: Classify role using new taxonomy
    # ==========================================================================
    classified_role = result.role
    if result.label and result.role in {
        EntityRole.AUTHORITY, EntityRole.WITNESS, EntityRole.UNKNOWN
    }:
        classified_role = _classify_role(result.label, result.role)

    if result.label and (result.label == "Individual (Unidentified)" or entity_category == "contextual"
                         or result.label[0].islower()):
        return None  # "He" and "the driver": see who_is_meant

    # Check if this is a Reporter mention
    if result.role == EntityRole.REPORTER:
        match_entity = reporter

    # Check for authority titles that might link to existing
    elif result.role == EntityRole.AUTHORITY or classified_role in {
        EntityRole.OFFICER, EntityRole.SUPERVISOR,
        EntityRole.INVESTIGATOR, EntityRole.MEDICAL_PROVIDER,
        EntityRole.LEGAL_COUNSEL
    }:
        # Look for existing entity with same label first (deduplication)
        if result.label:
            for ent in entities:
                if ent.label and ent.label.lower() == result.label.lower():
                    match_entity = ent
                    # V4: Upgrade role if we have better classification
                    if classified_role != EntityRole.AUTHORITY and ent.role == EntityRole.AUTHORITY:
                        ent.role = classified_role
                    break

        if not match_entity:
            # Create new entity with classified role
            match_entity = Entity(
                id=new_id("ent"),
                type=result.type,
                role=classified_role,
                label=result.label,
                mentions=[]
            )
            entities.append(match_entity)

    # Check for existing entity with same label (general case)
    elif result.label:
        for ent in entities:
            if ent.label and ent.label.lower() == result.label.lower():
                match_entity = ent
                break

        if not match_entity and result.is_new:
            # Create new entity with classified role
            match_entity = Entity(
                id=new_id("ent"),
                type=result.type,
                role=classified_role,
                label=result.label,
                mentions=[]
            )
            entities.append(match_entity)

    # Record mention locations
    if match_entity and result.mentions:
        for start, end, text in result.mentions:
            pending_mentions[match_entity.id].append(MentionLocation(
                segment_id=segment_id,
                start_char=start,
                end_char=end,
                text=text
            ))

    return match_entity


def _resolve_mentions_to_spans(
    entities: list[Entity],
    pending_mentions: dict[str, list[MentionLocation]],
    spans: list[SemanticSpan]
) -> None:
    """
    Resolve pending mention locations to span IDs.

    For each mention, find the span that contains or overlaps with it.
    Store the span ID (not text) in Entity.mentions.
    """
    # Build span index by segment for efficient lookup
    spans_by_segment: dict[str, list[SemanticSpan]] = defaultdict(list)
    for span in spans:
        spans_by_segment[span.segment_id].append(span)

    for entity in entities:
        resolved_span_ids = []

        for mention in pending_mentions.get(entity.id, []):
            # Find span that contains this mention
            matching_span = _find_overlapping_span(
                mention.segment_id,
                mention.start_char,
                mention.end_char,
                spans_by_segment
            )

            if matching_span:
                # Avoid duplicates
                if matching_span.id not in resolved_span_ids:
                    resolved_span_ids.append(matching_span.id)
            else:
                # No matching span found - store as text fallback with marker
                fallback = f"text:{mention.text}"
                if fallback not in resolved_span_ids:
                    resolved_span_ids.append(fallback)

        entity.mentions = resolved_span_ids


def _find_overlapping_span(
    segment_id: str,
    start_char: int,
    end_char: int,
    spans_by_segment: dict[str, list[SemanticSpan]]
) -> SemanticSpan | None:
    """Find a span that overlaps with the given character range."""
    for span in spans_by_segment.get(segment_id, []):
        # Check if ranges overlap
        if span.start_char <= start_char and end_char <= span.end_char:
            return span
        elif start_char <= span.start_char and span.end_char <= end_char:
            return span
        elif span.start_char <= start_char < span.end_char:
            return span
        elif span.start_char < end_char <= span.end_char:
            return span

    return None


