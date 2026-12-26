"""
Pass 30 — Identifier Extraction

Extracts identifiers (badge numbers, locations, times, etc.)
from segments using regex patterns and NER.

Identifiers are critical for legal documentation and must
be preserved exactly as stated in the original narrative.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from spacy.tokens import Doc

from ntnrt.core.context import TransformContext
from ntnrt.core.logging import get_pass_logger
from ntnrt.ir.enums import IdentifierType
from ntnrt.ir.schema_v0_1 import Identifier
from ntnrt.nlp.clean_report import find_numbers, same_number
from ntnrt.nlp.relations import find_relations
from ntnrt.nlp.spacy_loader import get_nlp, text_of
from ntnrt.nlp.things import COLOR, MAKE

PASS_NAME = "p30_extract_identifiers"
log = get_pass_logger(PASS_NAME)

# Regex patterns for common identifiers
IDENTIFIER_PATTERNS = {
    IdentifierType.BADGE_NUMBER: [
        r'\b(?:[Bb]adge|[Ss]hield)\s*#?\s*(\d{3,8})\b',
        r'\b(?:[Bb]adge|[Ss]hield)\s+(?:number|no\.?)\s*(?::|(?:is|was)\s)?\s*#?(\d{3,8})\b',
        r'\b[Oo]fficer\s+#?\s*(\d{3,8})\b',
        # "Officer Marsh (#4471)"
        r"\b(?:Officer|Deputy|Sergeant|Detective|Trooper|Constable|Sgt\.?|Det\.?)\s+(?:[A-Z][\w'’-]+\s+){1,2}\(#?(\d{3,8})\)",
        r'\b[Uu]nit\s*#?\s*(\d{2,6})\b',
    ],
    IdentifierType.EMPLOYEE_ID: [
        r'\b[Ee]mployee\s*(?:ID|#)\s*:?\s*((?=[A-Z]*\d)\w{4,12})\b',
    ],
    IdentifierType.VEHICLE_PLATE: [
        r'\b(?:license\s+)?plate\s*:?\s*((?=[A-Z]*\d)[A-Z0-9]{5,8})\b',
        # With its capitals: not "at 118 Elm", "red 2019" or "at 937-". And not a part of "OL-2023-0447"
        r'(?<![\w-])((?-i:[A-Z]{2,3}[-\s]?\d{3,4}(?:[-\s]?[A-Z]{1,3})?))\b(?!-)',
    ],
    IdentifierType.TIME: [
        # Full time with minutes required: "11:30 PM"
        r'\b(\d{1,2}:\d{2}\s*(?:AM|PM|am|pm)?)\b',
        # Hour only with AM/PM: "11 PM" but not just digits
        r'\b(\d{1,2}\s+(?:AM|PM|am|pm))\b',
        # "around 11:30 PM" - capture the time part only
        r'\b(?:around|approximately|about)\s+(\d{1,2}(?::\d{2})?\s*(?:AM|PM|am|pm))\b',
    ],
    IdentifierType.DATE: [
        r'\b(\d{1,2}/\d{1,2}/\d{2,4})\b',
        r'(?<![\w-])(\d{1,2}-\d{1,2}-\d{2,4})\b(?!-)',
        r'\b((?:January|February|March|April|May|June|July|August|September|October|November|December)\s+\d{1,2}(?:st|nd|rd|th)?(?:,?\s+\d{4})?)\b',
        r'\b(\d{1,2}(?:st|nd|rd|th)?\s+(?:of\s+)?(?:January|February|March|April|May|June|July|August|September|October|November|December)(?:,?\s+\d{4})?)\b',
    ],
    IdentifierType.LOCATION: [
        # Street addresses MUST have a street suffix to match
        # "near Main Street", "at Oak Avenue" - requires Street/Ave/etc.
        r'\b(?:at|on|near)\s+(?:the\s+)?([A-Z][a-z]+(?:\s+[A-Z][a-z]+)?\s+(?:Street|St\.?|Avenue|Ave\.?|Boulevard|Blvd\.?|Road|Rd\.?|Drive|Dr\.?|Lane|Ln\.?|Highway|Hwy\.?))\b',

        # "corner of Main and Oak" - intersection without suffix
        r'\b(?:corner\s+of|intersection\s+of)\s+([A-Z][a-z]+(?:\s+(?:Street|St\.?))?\s+(?:and|&)\s+[A-Z][a-z]+(?:\s+(?:Avenue|Ave\.?))?)\b',

        # Numbered addresses: "123 Main Street"
        r'\b(\d+\s+[A-Z][a-z]+(?:\s+[A-Z][a-z]+)?\s+(?:Street|St\.?|Avenue|Ave\.?|Boulevard|Blvd\.?|Road|Rd\.?|Drive|Dr\.?|Lane|Ln\.?))\b',
    ],
}

# =============================================================================
# V4: Identifier Validation
# =============================================================================

# Invalid time patterns - these are parsing artifacts, not real times
INVALID_TIME_PATTERNS = [
    r'^(?:0|00|1[3-9]|[2-9]\d)\s*(PM|AM|pm|am)$',  # "30 PM" - minute without hour
    r'^:\d{2}',                    # ":30" - orphaned minutes
]

# Duration patterns - should be classified differently if we add DURATION type
DURATION_PATTERNS = [
    r'(?:about|around|approximately|nearly|almost|over)?\s*\d+\s*(?:minutes?|hours?|mins?|hrs?)',
]

_COUNT = (
    r"\d+|an?|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|"
    r"twenty|thirty|few|several|many|some|couple"
)

# Vague temporal - low confidence markers
VAGUE_TEMPORAL_PATTERNS = [
    r'^(?:night|morning|afternoon|evening|later|earlier)$',
    r'^(?:hours?|days?|weeks?|months?)$',  # Just "hours" is vague
]

# Not temporal - age patterns that look like decades
NOT_TEMPORAL_PATTERNS = [
    r'^\d{2}s$',          # "40s" as age
    r'^(?:in )?(?:his|her|their) \d{2}s$',  # "in his 40s"
]


# What a date with digits in it has: "March 5th", "2 days ago", "the 1990s", "2019", "3/14/24", "2025-08-14"
_LOOKS_LIKE_A_DATE = re.compile(
    r"\b(?:jan|feb|mar|apr|may|june?|july?|aug|sept?|oct|nov|dec)(?:\b|[a-z]*r?y\b|[a-z]*ber\b|ch\b|il\b|ust\b)"
    r"|\b(?:mon|tues|wednes|thurs|fri|satur|sun)day|\b(?:day|night|week|weekend|month|year|decade|century|spring|summer|fall|autumn|winter)s?\b"
    r"|(?<!(?-i:[A-Z])-)\b(?:19|20)\d\ds?\b(?!-\d{3,})|\b\d{1,2}(?:st|nd|rd|th)\b|\b\d{1,4}[/.-]\d{1,2}[/.-]\d{1,4}\b",
    re.IGNORECASE,
)
# "RAM 1500" is a car, and "ACB 2024" is a plate only if the sentence is about a vehicle
_ABOUT_A_VEHICLE = re.compile(
    rf"\b(?:plates?|registration|tags?|cars?|trucks?|vans?|minivan|suv|sedan|pickup|vehicles?|motorcycle|cruiser|cab|taxi|bus|(?-i:{MAKE}))\b",
    re.IGNORECASE,
)
# What a number is here. The others are of the type "other", with the narrator's word for them
_TYPE_OF_NUMBER = {
    "plate": IdentifierType.VEHICLE_PLATE, "badge": IdentifierType.BADGE_NUMBER,
    "employee": IdentifierType.EMPLOYEE_ID, "staff": IdentifierType.EMPLOYEE_ID, "personnel": IdentifierType.EMPLOYEE_ID,
}
# Not listed, and still no date, plate or place. The narrative has them
_NOT_LISTED = {
    "email", "web address", "extension", "birth date", "house number", "apartment", "hotline",
    "social security", "account", "passport", "medical record", "card", "number", "unit",
}


def _is_valid_time(value: str) -> tuple[bool, float]:
    """
    V4: Validate a time identifier.

    Returns (is_valid, confidence).
    Rejects parsing artifacts like "30 PM" and vague words like "night", "hours".
    """
    value = value.strip()

    # Check for invalid patterns
    for pattern in INVALID_TIME_PATTERNS:
        if re.match(pattern, value, re.IGNORECASE):
            return (False, 0.0)

    # V4: Reject vague temporal words as TIME - they're not clock times
    for pattern in VAGUE_TEMPORAL_PATTERNS:
        if re.match(pattern, value, re.IGNORECASE):
            log.debug(
                "rejected_vague_time",
                value=value,
                reason="not_a_clock_time",
            )
            return (False, 0.0)  # Reject entirely - "night" is not a time

    # Proper times: "11:30 PM", "3:45 am", "11 PM"
    if re.match(r'^\d{1,2}:\d{2}\s*(AM|PM|am|pm)?$', value):
        return (True, 0.95)  # High confidence

    if re.match(r'^\d{1,2}\s+(AM|PM|am|pm)$', value):
        return (True, 0.9)  # Hour only, still valid

    # "about 20 minutes" is a DURATION, not a TIME
    for pattern in DURATION_PATTERNS:
        if re.match(pattern, value, re.IGNORECASE):
            log.debug(
                "rejected_duration_as_time",
                value=value,
                reason="duration_not_time",
            )
            return (False, 0.0)  # Reject - should be DURATION type

    # "one night", "that evening" name no clock time
    if not re.search(r'\d|\b(?:noon|midnight|midday|o\'clock)\b', value, re.IGNORECASE):
        return (False, 0.0)

    # If no AM/PM and no colon, it's low confidence
    if not re.search(r'(AM|PM|am|pm|:|hour)', value):
        return (True, 0.5)  # Low confidence

    return (True, 0.8)


def _is_valid_date(value: str) -> tuple[bool, float]:
    """
    V4: Validate a date identifier.

    Returns (is_valid, confidence).
    Rejects:
    - Non-date patterns like "40s" (age)
    - Unanchored relative dates like "today", "the next day"
      (NTNRT must not invent temporal anchors)
    """
    value = value.strip()
    value_lower = value.lower()

    # "six years", "the past two days": how long, not when
    if re.search(r'\b(years?|months?|weeks?|days?|hours?|minutes?)$', value_lower) and re.match(
        rf'^(?:about |around |over |almost |nearly |the |past |last )*(?:{_COUNT})\b', value_lower
    ):
        return (False, 0.0)

    # "My case number is 25-00817", "going 58 in a 45", "Newark, NJ 07102", "15 years old"
    if re.search(r'\d', value) and not _LOOKS_LIKE_A_DATE.search(value) or re.search(r'\bold$', value_lower):
        return (False, 0.0)

    # V4 ALPHA: Reject unanchored relative dates
    # These are relative and cannot be resolved without external context
    unanchored_dates = {
        "today", "yesterday", "tomorrow",
        "the next day", "next day",
        "the following day", "following day",
        "the day after", "the day before",
        "last week", "next week", "this week",
        "last month", "next month", "this month",
        "later that day", "earlier that day",
        "three months later", "months later", "weeks later", "days later",
    }

    if value_lower in unanchored_dates:
        return (False, 0.0)

    # Also check for patterns like "X days/weeks/months later"
    if re.match(r'^\w+\s+(days?|weeks?|months?)\s+(later|earlier|before|after)$', value_lower):
        return (False, 0.0)

    # "It went on for months"
    if re.fullmatch(r'(?:hours?|days?|weeks?|months?|years?)', value_lower):
        return (False, 0.0)

    # Check for non-temporal patterns (age decades)
    for pattern in NOT_TEMPORAL_PATTERNS:
        if re.match(pattern, value, re.IGNORECASE):
            return (False, 0.0)

    # Check for vague temporal
    for pattern in VAGUE_TEMPORAL_PATTERNS:
        if re.match(pattern, value, re.IGNORECASE):
            return (True, 0.3)  # Valid but very low confidence

    return (True, 0.9)


def _looks_like_person_name(text: str, doc: Doc) -> bool:
    """
    V4: Check if a string looks like a person name.

    Used to filter person names from location identifiers.
    Checks:
    1. If it starts with a title (Officer, Dr., etc.)
    2. If it's a single capitalized word that appears as PERSON elsewhere
    3. If all tokens are PROPN (proper nouns)
    """
    text_lower = text.lower().strip()

    # Title prefixes that indicate a person
    person_titles = {
        "officer", "officers", "deputy", "sergeant", "sgt", "sgt.",
        "detective", "lieutenant", "captain", "chief",
        "dr", "dr.", "doctor", "nurse", "mr", "mr.", "mrs", "mrs.",
        "ms", "ms.", "miss",
    }

    first_word = text_lower.split()[0] if text_lower.split() else ""
    if first_word in person_titles:
        return True

    # Check if all words are capitalized (typical of person names)
    words = text.split()
    if all(w[0].isupper() and len(w) > 1 for w in words if w):
        # Now check if this exact span or text is tagged as PERSON elsewhere
        for ent in doc.ents:
            if ent.label_ == "PERSON" and ent.text.lower() == text_lower:
                return True

        # "Jamal", after "my friend Jamal Price"
        if len(words) == 1 and any(
            text_lower in relation.name.lower().split() for relation in find_relations(text_of(doc))
        ):
            return True

        # Single capitalized word - likely a name (surname)
        if len(words) == 1 and not any(kw in text_lower for kw in ["street", "avenue", "hospital", "cafe", "store", "building"]):
            # Could be a standalone surname like "Marcus", "Jenkins"
            for ent in doc.ents:
                if ent.label_ == "PERSON" and text_lower in ent.text.lower():
                    return True

    return False


def _deduplicate_identifiers(identifiers: list[Identifier]) -> list[Identifier]:
    """
    V4: Remove duplicate identifiers.

    Keeps the first occurrence of each (type, value) pair.
    """
    seen = set()
    result = []

    for ident in identifiers:
        key = (ident.type, ident.value.lower().strip())
        if key not in seen:
            seen.add(key)
            result.append(ident)

    return result

def extract_identifiers(ctx: TransformContext) -> TransformContext:
    """
    Extract identifiers from segments.

    This pass:
    - Uses regex patterns for structured identifiers
    - Uses spaCy NER for names and locations
    - Creates Identifier objects with exact source text
    - Links identifiers to source segments
    """
    if not ctx.segments:
        ctx.add_diagnostic(
            level="warning",
            code="NO_SEGMENTS",
            message="No segments to extract from",
            source=PASS_NAME,
        )
        return ctx

    identifiers: list[Identifier] = []
    id_counter = 0

    # V4: Create full-document spaCy doc for cross-segment person detection
    phones = ctx.request.phones
    nlp = get_nlp()
    full_text = " ".join(seg.text for seg in ctx.segments)
    full_doc = nlp(full_text)

    for segment in ctx.segments:
        # Extract via regex patterns
        numbers = find_numbers(segment.text)
        if phones:  # In a report with labels, only the clean report knows which numbers are phone numbers
            known = [(*m.span(), "phone") for m in re.finditer(rf"\b(?:{'|'.join(phones)})\b", segment.text)]
            numbers = sorted([n for n in numbers if not any(n[0] < e and s < n[1] for s, e, _ in known)] + known)
        regex_ids = _extract_regex_identifiers(segment.text, segment.id, numbers)
        regex_ids.extend(_typed_numbers(segment.text, segment.id, numbers, regex_ids, phones))
        identifiers.extend(regex_ids)
        id_counter += len(regex_ids)

        # Extract via NER (with full_doc for cross-segment person detection)
        ner_ids = [
            found for found in _extract_ner_identifiers(segment.text, segment.id, full_doc)
            if found.type == IdentifierType.NAME or not _is_in_a_number(found.start_char, found.end_char, numbers)
        ]

        # Deduplicate against regex matches
        for ner_id in ner_ids:
            # Check if this overlaps with a regex match
            overlaps = any(
                _ranges_overlap(
                    (ner_id.start_char, ner_id.end_char),
                    (rid.start_char, rid.end_char)
                )
                for rid in regex_ids
            )
            if not overlaps:
                identifiers.append(ner_id)
                id_counter += 1

    # V4: Deduplicate identifiers (removes duplicate time/date/etc. values)
    before_count = len(identifiers)
    identifiers = _deduplicate_identifiers(identifiers)
    if len(identifiers) < before_count:
        log.debug(
            "deduplicated_identifiers",
            before=before_count,
            after=len(identifiers),
            removed=before_count - len(identifiers),
        )

    ctx.identifiers = identifiers

    # Count by type
    type_counts: dict[str, int] = {}
    for ident in identifiers:
        type_counts[ident.type.value] = type_counts.get(ident.type.value, 0) + 1

    log.info("extracted",
        total_identifiers=len(identifiers),
        **type_counts,
    )

    ctx.add_trace(
        pass_name=PASS_NAME,
        action="extracted_identifiers",
        after=f"{len(identifiers)} identifiers: {type_counts}",
    )

    return ctx


def _is_in_a_number(start: int, end: int, numbers: list[tuple[int, int, str]]) -> bool:
    """Not "March 3rd, 2020" as somebody's birth date, and not "412" of "412 Elm Street"."""
    return any(start < e and s < end for s, e, kind in numbers if kind not in {"birth date", "house number"})


def _typed_numbers(
    text: str, segment_id: str, numbers: list[tuple[int, int, str]], known: list[Identifier], phones: Mapping[str, str],
) -> list[Identifier]:
    """Every number that the narrator introduces ("my case number is OL-2023-0447"), as what it is."""
    said = {(i.type, i.value) for i in known}
    results: list[Identifier] = []
    for start, end, kind in numbers:
        id_type = _TYPE_OF_NUMBER.get(kind, IdentifierType.OTHER)
        if kind in _NOT_LISTED or (id_type, text[start:end]) in said:
            continue
        results.append(Identifier(
            id=f"id_num_{len(results):03d}",
            type=id_type,
            value=text[start:end],
            label=kind if id_type == IdentifierType.OTHER else None,
            same=phones.get(text[start:end]) or same_number(kind, text[start:end]) if kind == "phone" else None,
            original_text=text[start:end],
            start_char=start,
            end_char=end,
            source_segment_id=segment_id,
            confidence=0.9,
        ))
    return results


def _extract_regex_identifiers(
    text: str, segment_id: str, numbers: list[tuple[int, int, str]],
) -> list[Identifier]:
    """
    Extract identifiers using regex patterns.

    V4: Applies validation to reject artifacts and adjust confidence.
    """
    results: list[Identifier] = []

    for id_type, patterns in IDENTIFIER_PATTERNS.items():
        for pattern in patterns:
            try:
                for match in re.finditer(pattern, text, re.IGNORECASE):
                    # Get the captured group or full match
                    value = match.group(1) if match.groups() else match.group()
                    confidence = 0.9  # Default confidence
                    if id_type != IdentifierType.BADGE_NUMBER and _is_in_a_number(*match.span(1), numbers):
                        continue  # `_typed_numbers` says what it is
                    if id_type == IdentifierType.VEHICLE_PLATE and (
                        not _ABOUT_A_VEHICLE.search(text) or re.match(rf"(?:{MAKE})\b", value, re.IGNORECASE)
                    ):
                        continue

                    # V4: Validate time identifiers
                    if id_type == IdentifierType.TIME:
                        is_valid, conf = _is_valid_time(value)
                        if not is_valid:
                            log.debug(
                                "rejected_invalid_time",
                                value=value,
                                reason="parsing_artifact",
                            )
                            continue  # Skip invalid times
                        confidence = conf

                    # V4: Validate date identifiers
                    elif id_type == IdentifierType.DATE:
                        is_valid, conf = _is_valid_date(value)
                        if not is_valid:
                            log.debug(
                                "rejected_invalid_date",
                                value=value,
                                reason="not_a_date",
                            )
                            continue  # Skip invalid dates
                        confidence = conf

                    results.append(Identifier(
                        id=f"id_{len(results):03d}",
                        type=id_type,
                        value=value,
                        original_text=match.group(),
                        start_char=match.start(),
                        end_char=match.end(),
                        source_segment_id=segment_id,
                        confidence=confidence,
                    ))
            except re.error:
                continue  # Skip invalid patterns

    return results


def _extract_ner_identifiers(text: str, segment_id: str, full_doc: Doc | None = None) -> list[Identifier]:
    """
    Extract identifiers using spaCy NER.

    Args:
        text: Segment text to analyze
        segment_id: ID of the source segment
        full_doc: Optional full-document spaCy doc for cross-segment person detection
    """
    results: list[Identifier] = []

    nlp = get_nlp()
    doc = nlp(text)


    # Map spaCy entity types to our identifier types
    type_map = {
        "PERSON": IdentifierType.NAME,
        "GPE": IdentifierType.LOCATION,  # Geopolitical entity
        "LOC": IdentifierType.LOCATION,  # Non-GPE locations
        "FAC": IdentifierType.LOCATION,  # Facilities
        "TIME": IdentifierType.TIME,
        "DATE": IdentifierType.DATE,
    }

    # Stopwords - common false positives
    LOCATION_STOPLIST = {
        # Pronouns (spaCy sometimes mis-classifies)
        "me", "him", "her", "them", "us", "it",
        "my", "his", "her", "their", "our", "its",
        "myself", "himself", "herself", "themselves",
        "he", "she", "they", "we", "i", "you",
        # Common false positives
        "there", "here", "where", "somewhere", "anywhere",
        "scene", "place", "area", "spot",
    }

    DATE_STOPLIST = {
        # Age patterns are not dates
        "year-old", "years-old", "month-old", "months-old",
        # Ordinal indicators alone
        "1st", "2nd", "3rd", "4th", "5th",
    }

    # Patterns to reject
    AGE_PATTERN = re.compile(r'^\d{1,3}[-\s]?year[-\s]?old', re.IGNORECASE)
    MEDICAL_TERMS = {"ptsd", "adhd", "ocd", "gad", "mdd"}

    for ent in doc.ents:
        if ent.label_ not in type_map:
            continue

        ent_text_lower = ent.text.lower().strip()
        id_type = type_map[ent.label_]

        # Filter 1: Skip very short entities (likely noise)
        if len(ent.text.strip()) < 2:
            continue

        # Filter 2: Location stoplist and validation
        if id_type == IdentifierType.LOCATION:
            if ent_text_lower in LOCATION_STOPLIST:
                continue
            # Check if it's just a pronoun based on POS
            if len(list(ent)) == 1 and list(ent)[0].pos_ in ("PRON", "DET"):
                continue

            # V4: Check if this looks like a person name (title + name pattern)
            # e.g., "Marcus", "Officer Jenkins" should not be locations
            # Use full_doc for cross-segment person detection
            check_doc = full_doc if full_doc is not None else doc
            if _looks_like_person_name(ent.text, check_doc):

                log.debug(
                    "rejected_person_as_location",
                    value=ent.text,
                    reason="looks_like_person_name",
                )
                continue

        # Filter 3: Date validation
        if id_type == IdentifierType.DATE:
            # Skip age patterns
            if AGE_PATTERN.match(ent_text_lower):
                continue
            # Skip medical abbreviations
            if ent_text_lower in MEDICAL_TERMS:
                continue
            # Skip if contains stoplist terms
            if any(stop in ent_text_lower for stop in DATE_STOPLIST):
                continue
            # "a red 2019 Ford Mustang", "a 2016 blue Honda Civic"
            if re.fullmatch(r'(?:19|20)\d\d', ent.text) and re.match(rf' (?:(?:{COLOR}) )*(?:{MAKE})\b', text[ent.end_char:], re.IGNORECASE):
                continue
            # V4: Skip decade patterns like "40s", "30s" (age ranges)
            if re.match(r'^\d{2}s$', ent_text_lower):
                log.debug(
                    "rejected_age_range_as_date",
                    value=ent.text,
                    reason="age_decade_pattern",
                )
                continue
            # V4: Apply date validation
            is_valid, conf = _is_valid_date(ent.text)
            if not is_valid:
                continue

        # V4: Apply time validation for NER-extracted times
        if id_type == IdentifierType.TIME:
            is_valid, conf = _is_valid_time(ent.text)
            if not is_valid:
                log.debug(
                    "rejected_invalid_ner_time",
                    value=ent.text,
                    reason="failed_validation",
                )
                continue
        results.append(Identifier(
            id=f"id_ner_{len(results):03d}",
            type=id_type,
            value=ent.text,
            original_text=ent.text,
            start_char=ent.start_char,
            end_char=ent.end_char,
            source_segment_id=segment_id,
            confidence=0.7,  # Lower confidence for NER
        ))

    return results


def _ranges_overlap(r1: tuple[int, int], r2: tuple[int, int]) -> bool:
    """Check if two character ranges overlap."""
    return not (r1[1] <= r2[0] or r2[1] <= r1[0])
