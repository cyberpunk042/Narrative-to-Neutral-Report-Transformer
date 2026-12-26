"""
Structured Output Formatter V2 (Clean Architecture)

Pure formatting from SelectionResult. No classification. No selection logic.
Just formatting pre-selected, pre-classified atoms.

This is what the renderer SHOULD look like after Stage 3 completion.
"""

import re
from collections import Counter, defaultdict
from collections.abc import Iterable
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any

from ntnrt.core.excerpt import shorten
from ntnrt.ir.enums import EntityRole
from ntnrt.ir.schema_v0_1 import ReportSection
from ntnrt.nlp.factuality import is_a_claim, is_mainly_told, is_quoted, is_told_by_narrator
from ntnrt.nlp.observed_events import as_parsed, is_told, verbs_not_told
from ntnrt.nlp.referents import PERSON_NOUNS
from ntnrt.nlp.spacy_loader import get_nlp
from ntnrt.render.neutral import in_neutral_words, quoted, with_hedges
from ntnrt.render.page import Page
from ntnrt.render.verbatim import (
    ADMINISTRATIVE_HEADER,
    DENIALS_HEADER,
    NARRATIVE_NOTE,
    ORIGINAL_WORDING_HEADER,
    RESERVATIONS_HEADER,
    SOURCE_DERIVED_HEADER,
    TO_CHECK_HEADER,
    WITHOUT_EVENT_HEADER,
)

if TYPE_CHECKING:
    from ntnrt.selection.models import SelectionResult


# V7.3: Helper for filtering and deduplicating statement text
# V7.5: Replaced FRAGMENT_PATTERNS with NLP-based detection
MIN_MEANINGFUL_LENGTH = 25  # Skip fragments shorter than this


def _is_meaningful_text(text: str, stmt: Any = None) -> bool:
    """
    Check if text is meaningful enough to display.

    V7.5: Now uses NLP-based detection via AtomicStatement.is_complete_sentence
    instead of brittle string pattern matching.
    """
    stripped = text.strip()

    # Too short
    if len(stripped) < MIN_MEANINGFUL_LENGTH:
        return False

    # V7.5: Check statement completeness if available
    if stmt is not None:
        is_complete = getattr(stmt, 'is_complete_sentence', None)
        if is_complete is not None:
            return bool(is_complete)

    # Fallback for legacy data: use NLP analysis
    # Import here to avoid circular imports and only when needed
    try:
        from ntnrt.nlp.spacy_loader import get_nlp
        nlp = get_nlp()
        doc = nlp(stripped)

        # Check for subject
        subject_deps = {'nsubj', 'nsubjpass', 'expl', 'csubj', 'csubjpass'}
        has_subject = any(tok.dep_ in subject_deps for tok in doc)

        # Check for main verb (V7.5.1: include AUX as ROOT for copular sentences)
        has_main_verb = any(
            (tok.pos_ == 'VERB' and tok.dep_ not in ('aux', 'auxpass')) or
            (tok.pos_ == 'AUX' and tok.dep_ == 'ROOT')
            for tok in doc
        )

        # V7.5.1: Check for subordinating conjunction (dependent clause)
        has_subordinator = any(tok.dep_ == 'mark' and tok.pos_ == 'SCONJ' for tok in doc)
        if has_subordinator:
            return False

        # V7.5.2: Check for relative pronouns at start
        relative_pronouns = {'which', 'who', 'whom', 'whose'}
        if doc and doc[0].text.lower() in relative_pronouns:
            return False

        return has_subject and has_main_verb
    except Exception:
        # If NLP fails, default to True (don't filter)
        return True

def _dedupe_key(text: str) -> str:
    """Generate a key for deduplication (lowercased, stripped)."""
    return text.strip().lower()[:50]


def format_structured_output_v2(
    selection_result: "SelectionResult",
    entities: list[Any],
    events: list[Any],
    identifiers: list[Any],
    timeline: list[Any] | None = None,
    time_gaps: list[Any] | None = None,
    atomic_statements: list[Any] | None = None,
    segments: list[Any] | None = None,  # V7: For event_generator
    metadata: Any = None,
    rendered_text: str = "",
    sections: list[ReportSection] | None = None,
) -> str:
    """
    Format a structured report from pre-selected atoms.

    This is PURE FORMATTING. All decisions about what to include
    were made by p55_select and stored in SelectionResult.

    Args:
        selection_result: REQUIRED - Contains IDs of what to render in each section
        entities: List of Entity objects (for lookup by ID)
        events: List of Event objects (for lookup by ID)
        identifiers: List of Identifier objects
        timeline: Optional list of TimelineEntry objects
        time_gaps: Optional list of TimeGap objects
        atomic_statements: Optional list of AtomicStatement objects
        metadata: Optional metadata with speech_acts etc.
        rendered_text: Optional rendered narrative text
        sections: Receives the sections as data

    Returns:
        Formatted plain text report
    """
    sel = selection_result
    lines = Page(segment.id for segment in segments or [])

    # Build lookups
    entity_lookup = {e.id: e for e in entities} if entities else {}
    event_lookup = {e.id: e for e in events} if events else {}
    timeline_lookup = {e.id: e for e in timeline} if timeline else {}

    # V7 / Stage 3: Build statement lookup by ID for new SelectionResult fields
    statement_lookup = {}
    if atomic_statements:
        for stmt in atomic_statements:
            statement_lookup[stmt.id] = stmt

    # Build statements by epistemic type (legacy - for backwards compat)
    statements_by_epistemic = defaultdict(list)
    if atomic_statements:
        for stmt in atomic_statements:
            epistemic = getattr(stmt, 'epistemic_type', 'unknown')
            statements_by_epistemic[epistemic].append(stmt)

    # =========================================================================
    # HEADER
    # =========================================================================
    lines.append("═" * 70)
    lines.append("                        NEUTRALIZED REPORT")
    lines.append("═" * 70)
    lines.append("")
    if any("alleged" in t.replacement_text for s in segments or [] for t in getattr(s, "transforms", [])):
        lines.append(ALLEGEDLY_NOTE)
        lines.append("")

    # =========================================================================
    # SECTION 1: PARTIES
    # =========================================================================
    _render_parties(lines, sel, entity_lookup)

    # =========================================================================
    # SECTION 2: REFERENCE DATA
    # =========================================================================
    _render_reference_data(lines, identifiers, entities, segments)

    # =========================================================================
    # ACCOUNT SUMMARY HEADER (V1 compatibility)
    # =========================================================================
    lines.append("═" * 70)
    lines.append("                         ACCOUNT SUMMARY")
    lines.append("═" * 70)
    lines.append("")

    # =========================================================================
    # SECTION 3: OBSERVED EVENTS (STRICT)
    # =========================================================================
    # A complaint is a follow-up and an administrative action: it stands under the second only
    admin_actions = _admin_actions(sel, statement_lookup)
    follow_up = [
        (text, origin) for text, origin in _follow_up_events(sel, event_lookup, segments)
        if not _is_told_in_full(text, origin, admin_actions)
    ]
    admin_actions = [(text, origin) for text, origin in admin_actions if not _is_told_in_full(text, origin, follow_up)]
    told = _render_observed_events(
        lines, sel, event_lookup, events, segments, atomic_statements, entities, [*follow_up, *admin_actions])

    # =========================================================================
    # SECTION 3.5: DENIALS
    # =========================================================================
    denied_segments = _render_denials(lines, sel, statement_lookup, segments, {_plain(claim) for event in events or [] if (claim := _claim(event, told))})

    # =========================================================================
    # V10: SECTION 3.6: REPORTED CLAIMS (as told to Reporter)
    # =========================================================================
    medical = {stmt.segment_id for stmt_id in sel.medical_findings if (stmt := statement_lookup.get(stmt_id))}
    reported_claim_ids = _render_reported_claims(lines, events or [], denied_segments, told, [
        segment for segment in segments or [] if segment.id not in medical])

    # =========================================================================
    # SECTION 3.7: SAID WITH A RESERVATION
    # =========================================================================
    reserved = _render_reservations(lines, sel, events, denied_segments, told, reported_claim_ids, segments or [])

    # =========================================================================
    # SECTION 4: FOLLOW-UP ACTIONS
    # =========================================================================
    _render_follow_up_events(lines, follow_up)

    # =========================================================================
    # V7 / Stage 3: SECTION 5: ITEMS DISCOVERED
    # =========================================================================
    _render_items_discovered(lines, metadata)

    # =========================================================================
    # SECTION 6: SENTENCES WITHOUT A LISTED EVENT
    # =========================================================================
    # Written last, because it holds every sentence that no other section shows
    place, section_place = len(lines), len(lines.sections)

    # =========================================================================
    # SECTION 7: SOURCE-DERIVED INFORMATION
    # =========================================================================
    _render_source_derived(lines, sel, event_lookup)

    # =========================================================================
    # V7 / Stage 3: SECTION 8-12: SELF-REPORTED (5 subsections)
    # =========================================================================
    _render_self_reported_v2(lines, sel, statement_lookup)

    # =========================================================================
    # V7 / Stage 3: SECTION 13: LEGAL ALLEGATIONS
    # =========================================================================
    _render_legal_allegations(lines, sel, statement_lookup)

    # =========================================================================
    # SECTION 14: REPORTER DESCRIPTIONS (CHARACTERIZATIONS)
    # =========================================================================
    _render_reporter_descriptions(lines, statements_by_epistemic)

    # =========================================================================
    # V7 / Stage 3: SECTION 15: REPORTER INFERENCES
    # =========================================================================
    _render_inferences(lines, sel, statement_lookup)

    # =========================================================================
    # V7 / Stage 3: SECTION 16: REPORTER INTERPRETATIONS
    # =========================================================================
    _render_interpretations(lines, sel, statement_lookup)

    # =========================================================================
    # V7 / Stage 3: SECTION 17: CONTESTED ALLEGATIONS
    # =========================================================================
    _render_contested(lines, sel, statement_lookup)

    # =========================================================================
    # SECTION 18: MEDICAL FINDINGS
    # =========================================================================
    _render_medical_findings_v2(lines, sel, statement_lookup)

    # =========================================================================
    # V7 / Stage 3: SECTION 19: ADMINISTRATIVE ACTIONS
    # =========================================================================
    _render_admin_actions(lines, admin_actions)

    # =========================================================================
    # SECTION 20: PRESERVED QUOTES
    # =========================================================================
    _render_quotes(lines, sel, metadata, entities)

    # =========================================================================
    # SECTION 21: RECONSTRUCTED TIMELINE
    # =========================================================================
    _render_timeline(lines, sel, timeline_lookup, event_lookup, segments)

    # =========================================================================
    # SECTION 22: INVESTIGATION QUESTIONS
    # =========================================================================
    _render_investigation_questions(lines, time_gaps or [], atomic_statements or [], events)

    # =========================================================================
    # SECTION 22.5: ORIGINAL WORDING
    # =========================================================================
    _render_original_wording(lines, segments)
    _render_to_check(lines, segments)
    _render_not_analyzed(lines, getattr(metadata, "set_aside", None) or [], segments or [])

    without_event = Page(lines.numbers)
    _render_without_event(without_event, sel, events or [], denied_segments, told, reserved, segments or [], lines)
    lines[place:place] = without_event
    lines.sections[section_place:section_place] = without_event.sections

    # =========================================================================
    # SECTION 23: RAW NARRATIVE
    # =========================================================================
    if rendered_text:
        lines.append("─" * 70)
        lines.append("")
        lines.section("narrative", "RAW NEUTRALIZED NARRATIVE (AUTO-GENERATED)")
        lines.append(NARRATIVE_NOTE)
        lines.append("")
        lines.item(rendered_text, rendered_text)
        lines.append("")

    # =========================================================================
    # FOOTER
    # =========================================================================
    lines.append("═" * 70)

    if sections is not None:
        sections += lines.sections
    return "\n".join(lines)


# =============================================================================
# SECTION RENDERERS - Pure formatting functions
# =============================================================================

def _render_parties(lines: Page, sel: "SelectionResult", entity_lookup: dict[str, Any]) -> None:
    """Render PARTIES section from pre-selected entity IDs."""
    if not (sel.incident_participants or sel.post_incident_pros or sel.mentioned_contacts):
        return

    lines.section("parties", "PARTIES")

    if sel.incident_participants:
        lines.append("  INCIDENT PARTICIPANTS:")
        for entity_id in sel.incident_participants:
            entity = entity_lookup.get(entity_id)
            if entity:
                _party(lines, entity, "incident_participants")

    if sel.post_incident_pros:
        lines.append("  PROFESSIONALS (MEDICAL, LEGAL, INVESTIGATIVE):")
        for entity_id in sel.post_incident_pros:
            entity = entity_lookup.get(entity_id)
            if entity:
                _party(lines, entity, "professionals")

    if sel.mentioned_contacts:
        lines.append("  MENTIONED CONTACTS:")
        for entity_id in sel.mentioned_contacts:
            entity = entity_lookup.get(entity_id)
            if entity:
                _party(lines, entity, "mentioned_contacts")

    lines.append("")


def _render_reference_data(
    lines: Page, identifiers: list[Any], entities: list[Any] | None = None, segments: list[Any] | None = None
) -> None:
    """Render REFERENCE DATA section with V1-style sub-structure."""
    if not identifiers:
        return

    ident_by_type = defaultdict(list)
    others = defaultdict(list)  # By the narrator's word for them: "case", "order"
    for ident in identifiers:
        ident_type = getattr(ident, 'type', None)
        if ident_type is not None and hasattr(ident_type, 'value'):
            ident_type = ident_type.value
        ident_type = str(ident_type) if ident_type else 'unknown'
        value = getattr(ident, 'value', str(ident))
        ident_by_type[ident_type].append(value)
        if ident_type == 'other':
            others[getattr(ident, 'label', None) or 'other'].append(value)

    if not ident_by_type:
        return

    def origin(value: str) -> list[str]:
        """Where the narrator says it. Only the first time was noted, so look for the others."""
        said = re.compile(rf"(?<![\w:]){re.escape(value)}(?!\w)", re.IGNORECASE)
        return [i.source_segment_id for i in identifiers if i.value == value] + [s.id for s in segments or [] if said.search(s.text)]

    lines.section("reference_data", "REFERENCE DATA")

    # INCIDENT DATETIME sub-section
    dates = ident_by_type.get('date', [])
    times = ident_by_type.get('time', [])
    if dates or times:
        # Which of several dates is "the incident" is not ours to decide
        lines.append("  DATES AND TIMES (as stated by Reporter):")
        for value in _deduplicate(sorted(dates, key=_date_vagueness)):
            lines.item(value, f"    Date: {value}", group="date", origin=origin(value))
        for value in _deduplicate(times):
            lines.item(value, f"    Time: {value}", group="time", origin=origin(value))
        lines.append("")

    # INCIDENT LOCATION sub-section
    locations = ident_by_type.get('location', [])
    if locations:
        lines.item(locations[0], f"  INCIDENT LOCATION: {locations[0]}", group="location", origin=origin(locations[0]))
        if len(locations) > 1:
            lines.append("  SECONDARY LOCATIONS:")
            for loc in locations[1:]:
                lines.item(loc, f"    • {loc}", group="location", origin=origin(loc))
        lines.append("")

    # OFFICER IDENTIFICATION sub-section (V7 FIX: Link badges to names)
    officer_titles = ['officer', 'sergeant', 'detective', 'captain', 'lieutenant', 'deputy']
    officers: list[tuple[str, str | None, list[str]]] = []
    linked_badges = set()

    # Build officer list from entities (with linked badges)
    if entities:
        for entity in entities:
            label = getattr(entity, 'label', None)
            role = getattr(entity, 'role', None)
            is_officer = role in {EntityRole.OFFICER, EntityRole.WITNESS_OFFICIAL}
            if label and (not is_unnamed(entity) or getattr(entity, "badge_number", None)) and (is_officer or any(t in label.lower() for t in officer_titles)):
                badge = getattr(entity, 'badge_number', None)
                if badge:
                    officers.append((label, f"Badge #{badge}", [*entity.named_in, *origin(str(badge))]))
                    linked_badges.add(str(badge))
                else:
                    officers.append((label, None, entity.named_in))

    # Add any unlinked badges from identifiers
    badges = ident_by_type.get('badge_number', [])
    unlinked_badges = [b for b in badges if str(b) not in linked_badges]

    if officers or unlinked_badges:
        lines.append("  OFFICER IDENTIFICATION:")
        for label, badge_note, places in officers:
            shown = f"    • {label} ({badge_note})" if badge_note else f"    • {label}"
            lines.item(label, shown, group="officer", note=badge_note, origin=places)
        for badge in unlinked_badges:
            lines.item(
                str(badge), f"    • Badge #{badge} (whose is not certain)", group="badge", note="whose is not certain",
                origin=origin(str(badge)),
            )
        lines.append("")

    # Other identifiers (vehicle, employee ID, etc.)
    # NOTE: 'name' excluded - names are shown in PARTIES section
    other_types = ['vehicle_plate', 'employee_id']
    has_other = others or any(ident_by_type.get(t) for t in other_types)
    if has_other:
        lines.append("  OTHER IDENTIFIERS:")
        for ident_type in other_types:
            values = ident_by_type.get(ident_type, [])
            if values:
                label = ident_type.replace('_', ' ').title()
                lines.append(f"    {label}: {', '.join(values)}")
                for value in values:
                    lines.note(value, group=ident_type, origin=origin(value))
        same = {i.value: getattr(i, 'same', None) or i.value for i in identifiers}
        for kind, spellings in others.items():
            # One phone number can be written in several ways. The first is shown
            first = {same[value]: value for value in reversed(spellings)}
            values = sorted(first.values(), key=spellings.index)
            label = kind if kind == 'ID' else f"{kind.capitalize()} number"
            lines.append(f"    {label}: {', '.join(values)}")
            for value in values:
                places = [place for way in spellings if same[way] == same[value] for place in origin(way)]
                lines.note(value, group='other', note=label, origin=places)
        lines.append("")

    # If we didn't add any sub-sections, add a blank line
    if not (dates or times or locations or badges or has_other):
        lines.append("")



def _render_observed_events(
    lines: Page,
    sel: "SelectionResult",
    event_lookup: dict[str, Any],
    events: list[Any] | None = None,
    segments: list[Any] | None = None,
    atomic_statements: list[Any] | None = None,
    entities: list[Any] | None = None,
    in_full: Iterable[tuple[str, list[str]]] = (),
) -> list[Any]:
    """Render OBSERVED EVENTS (STRICT) section. Returns the verbs of the listed events.

    `in_full`: what later sections say. An act that one of them tells with more detail is left to it.

    V7 FIX: Now uses event_generator.get_strict_event_sentences for high-quality
    event sentences with full targets (e.g., "jumped out of the car" not just "jumped").
    """
    if not sel.observed_events and not events:
        return []

    # There is no "Context:" line. It joined the first date, the first time and every
    # officer into one encounter, and read "I was shocked" as "feeling frightened".

    # =========================================================================
    # V7: Use event_generator for high-quality sentences
    # =========================================================================
    from ntnrt.render.event_generator import get_strict_event_sentences

    unclear: list[str] = []
    told: list[Any] = []
    sources: dict[str, str] = {}
    origins: dict[str, list[str]] = {}
    strict_sentences = get_strict_event_sentences(
        segments=segments or [],
        entities=entities,
        unclear=unclear,
        told=told,
        sources=sources,
        origins=origins,
    )

    in_full = list(in_full)
    short = {line for line in strict_sentences if _is_told_in_full(line, origins.get(line, []), in_full)}
    strict_sentences = [line for line in strict_sentences if line not in short]

    def said(line: str) -> str | None:
        """The narrator's sentence behind a line, unless it says the same."""
        sentence = sources.get(line, "")
        return sentence if sentence.rstrip(".") != line.rstrip(".") else None

    if strict_sentences or not short:
        lines.section("observed_events", "OBSERVED EVENTS (STRICT / CAMERA-FRIENDLY)")
    if strict_sentences:
        # Use high-quality sentences from event_generator
        lines.append("ℹ️ Fully normalized: Actor (entity/class) + action + object. No pronouns, quotes, or fragments.")
        lines.append("")

        for line in strict_sentences:
            lines.item(line, sentence=said(line), origin=origins.get(line, []))
    elif not short:
        lines.append("  (No event could be stated as actor + action + object; see the sections below.)")
    if strict_sentences or not short:
        lines.append("")

    if unclear:
        lines.section("unclear_events", "EVENTS WITH AN UNCLEAR PERSON")
        lines.append("ℹ️ Reporter's own word is in quotation marks where the narrative does not settle who or what is meant.")
        lines.append("")
        for line in unclear:
            lines.item(line, sentence=said(line), origin=origins.get(line, []))
        lines.append("")

    return told


_WHO = {"i", "me", "my", "mine", "reporter", "s", "the", "a", "an"}


def _is_told_in_full(short: str, origin: Iterable[Any], in_full: Iterable[tuple[str, Iterable[Any]]]) -> bool:
    """Does another line about the same sentence say all of this? "I" and "Reporter" are the same person."""
    words = set(_plain(short).split()) - _WHO
    return any(set(origin) & set(others) and words <= set(_plain(text).split()) for text, others in in_full)


def _without_parts(texts: list[str]) -> list[str]:
    """Each text once, and no clause next to the sentence it was taken from."""
    keys = {" ".join(text.lower().split()).rstrip(".!?"): text for text in reversed(texts)}
    return [text for key, text in reversed(keys.items()) if not any(key != other and key in other for other in keys)]


def _is_shown(page: Page, text: str, origin: Iterable[str], *, as_a_part: bool = False) -> bool:
    """
    Does a section show these words of these sentences already?

    As a whole line, or `as_a_part` of one. A sentence that stands in full under one
    heading is not repeated under the next: whoever reads it twice takes it for two.
    """
    words = _plain(text)
    numbers = {page.numbers[segment_id] for segment_id in origin if segment_id in page.numbers}
    return any(
        words == (line := _plain(item.text)) or as_a_part and words in line
        for section in page.sections if section.id not in _NO_PLACE | {"quotes", "quotes_unresolved", "items_discovered"}
        for item in section.items if numbers & set(item.said_in or ())
    )


def _render_statements(
    lines: Page, section_id: str, title: str, about: str, statements: Iterable[tuple[str, list[str]]]
) -> None:
    """A section of statements in the narrator's words. Only what no section before it shows in full."""
    new = [(text, origin) for text, origin in statements if not _is_shown(lines, text, origin)]
    whole = _without_parts([text for text, _ in new])
    if not whole:
        return
    lines.section(section_id, title)
    lines.append(about)
    lines.append("")
    for text in whole:
        lines.item(text, origin=[segment_id for other, origin in new if other == text for segment_id in origin])
    lines.append("")


def _statements(statement_ids: list[str], statement_lookup: dict[str, Any]) -> list[tuple[str, list[str]]]:
    found = (statement_lookup.get(statement_id) for statement_id in statement_ids)
    return [(statement.text, [statement.segment_id]) for statement in found if statement]


def _render_original_wording(lines: Page, segments: list[Any] | None) -> None:
    """Pair each neutral word in the narrative with the word Reporter used."""
    body = []
    items: list[dict[str, Any]] = []
    for segment in segments or []:
        kept = sorted(
            (t for t in getattr(segment, 'transforms', []) if t.keep_original),
            key=lambda t: t.start_offset,
        )
        if not kept:
            continue
        for change in kept:
            now = f'"{change.replacement_text}"' if change.replacement_text else "(left out)"
            was = re.sub(r"^(and|or|&)\s+|\s+(and|or|&)$", "", change.original_text.strip())
            body.append(f'  • "{was}" → {now}')
            items.append({
                "text": was, "replacement": change.replacement_text or None, "sentence": " ".join(segment.text.split()),
                "origin": [segment.id],
            })
        body.append(f"      Reporter's sentence: {' '.join(segment.text.split())}")
        body.append("")

    if body:
        lines.section("original_wording", ORIGINAL_WORDING_HEADER)
        lines.append("ℹ️ The narrative below uses other words here, or leaves the word out.")
        lines.append("")
        lines.extend(body)
        for item in items:
            lines.note(**item)


def _render_to_check(lines: Page, segments: list[Any] | None) -> None:
    """
    List judgments the narrative leaves in Reporter's words, for a person to decide.

    A word that comes back is printed once, with its first sentence. The data has every use.
    """
    found = [(doubt, " ".join(segment.text.split()), segment.id) for segment in segments or [] for doubt in getattr(segment, 'doubts', [])]
    if not found:
        return
    uses = Counter((doubt.text.lower(), doubt.kind) for doubt, *_ in found)

    lines.section("please_check", TO_CHECK_HEADER)
    lines.append("ℹ️ The narrative below leaves these words as written. Others may be missing here.")
    lines.append("")
    shown: set[tuple[str, str]] = set()
    last = None
    for doubt, sentence, segment_id in found:
        lines.note(doubt.text, note=doubt.kind, sentence=sentence, origin=[segment_id])
        key = (doubt.text.lower(), doubt.kind)
        if key in shown:
            continue
        shown.add(key)
        if last not in {None, sentence}:
            lines += [f"      Reporter's sentence: {last}", ""]
        times = f", {uses[key]} times" if uses[key] > 1 else ""
        counted = f"; because of: {', '.join(doubt.because)}" if doubt.because else ""
        lines.append(f'  • "{doubt.text}" ({doubt.kind}{times}{counted})')
        last = sentence
    lines += [f"      Reporter's sentence: {last}", ""]


def _render_not_analyzed(lines: Page, set_aside: list[Any], segments: list[Any]) -> None:
    """Sentences in another language. Nobody should think the report covers them."""
    if not set_aside:
        return
    lines.section("not_analyzed", "NOT ANALYZED (ANOTHER LANGUAGE)")
    lines.append("⚠️ Only English can be read. The rest of this report does not cover these sentences:")
    lines.append("")
    for sentence in set_aside:
        text = sentence.placeholder + sentence.ending
        lines.item(text, f"  • {text} [{sentence.language}]", note=sentence.language,
                   origin=[s.id for s in segments if sentence.placeholder in s.text])
    lines.append("")


def _render_denials(
    lines: Page,
    sel: "SelectionResult",
    statement_lookup: dict[str, Any],
    segments: list[Any] | None,
    claims: set[str],
) -> set[str]:
    """Render DENIALS and return the IDs of the segments it shows.

    Each denial is shown as the narrator's whole sentence. A shortened clause
    can change it: "I did not hit him until he hit me" is not "I did not hit him".
    """
    segment_text = {s.id: s.text for s in segments or []}
    groups = [
        ("ABOUT REPORTER", sel.reporter_denials),
        ("ABOUT OTHERS", sel.other_denials),
    ]
    shown: set[str] = set()
    body: list[str] = []
    items: list[dict[str, Any]] = []

    for title, statement_ids in groups:
        sentences = []
        for statement_id in statement_ids:
            stmt = statement_lookup.get(statement_id)
            if not stmt or stmt.segment_id in shown:
                continue
            words = segment_text.get(stmt.segment_id, "")
            if _plain(words) in claims and is_mainly_told(get_nlp()(words)) or _is_said_by_a_person(words):
                continue  # "He said it was delivered, but it was not": REPORTED CLAIMS has the whole sentence
            shown.add(stmt.segment_id)
            sentences.append((" ".join(segment_text.get(stmt.segment_id, stmt.text).split()), [stmt.segment_id]))
        if sentences:
            body.append(f"  {title}:")
            body.extend(f"    • {sentence}" for sentence, _ in sentences)
            items += [{"text": sentence, "group": title.lower().replace(" ", "_"), "certainty": "denied", "origin": origin}
                      for sentence, origin in sentences]
            body.append("")

    if body:
        lines.section("denials", DENIALS_HEADER)
        lines.append("ℹ️ What Reporter says did not happen, in Reporter's own words. Not verified.")
        lines.append("")
        lines.extend(body)
        for item in items:
            lines.note(**item)

    return shown


def _is_shown_denial(event: Any, denied_segments: set[str]) -> bool:
    """True if DENIALS already shows this event, so it is not an unresolved one."""
    return (
        getattr(event, 'factuality', 'asserted') == 'denied'
        and any(span in denied_segments for span in event.source_spans)
    )


def _follow_up_events(
    sel: "SelectionResult", event_lookup: dict[str, Any], segments: list[Any] | None = None
) -> list[tuple[str, list[str]]]:
    """The follow-up actions, and the segments of each.

    V7 FIX: Uses original description with pronoun replacement for complete sentences.
    """
    found: list[tuple[str, list[str]]] = []
    for event_id in sel.follow_up_events:
        event = event_lookup.get(event_id)
        if event:
            # V7 FIX: Check if neutralized_description is incomplete
            # (ends with just verb like "went." or missing location/target)
            neutralized = getattr(event, 'neutralized_description', None)
            description = event.description or ""

            # Use neutralized if it looks complete (>20 chars and has substance)
            # Otherwise use original description with pronoun replacement
            if neutralized and len(neutralized) > 20:
                text = neutralized
            else:
                # Use original description and apply pronoun replacement
                text = description

            # Comprehensive pronoun normalization (V1 A2.4 fix)
            text = re.sub(r'\bI\s+went\b', 'Reporter went', text)
            text = re.sub(r'\bI\s+filed\b', 'Reporter filed', text)
            text = re.sub(r'\bI\s+received\b', 'Reporter received', text)
            text = re.sub(r'\bI\s+was\b', 'Reporter was', text)
            text = re.sub(r'\bmy\s+', "Reporter's ", text, flags=re.IGNORECASE)
            text = re.sub(r'^I\s+', 'Reporter ', text)
            text = re.sub(r'\bI\s+', 'Reporter ', text)
            text = re.sub(r'\bme\b', 'Reporter', text)

            # Clean up characterizations
            text = re.sub(r'\bbrutally\b', '', text, flags=re.IGNORECASE)
            text = re.sub(r'\bdeliberately\b', '', text, flags=re.IGNORECASE)
            text = re.sub(r'\s+', ' ', text).strip()

            text = with_hedges(text, [s for s in segments or [] if s.id in event.source_spans])

            # Ensure ends with period
            if text and not text.endswith('.'):
                text += '.'

            found.append((text, event.source_spans))
    return found


def _render_follow_up_events(lines: Page, events: list[tuple[str, list[str]]]) -> None:
    """Render FOLLOW-UP ACTIONS section."""
    claims = [
        (item.text, item.said_in or []) for section in lines.sections if section.id == "reported_claims" for item in section.items
    ]
    events = [
        (text, origin) for text, origin in events if not _is_shown(lines, text, origin)
        and not _is_told_in_full(text, [lines.numbers.get(segment_id, 0) for segment_id in origin], claims)
    ]
    if not events:
        return
    lines.section("follow_up_events", "OBSERVED EVENTS (FOLLOW-UP ACTIONS)")
    for text, origin in events:
        lines.item(text, origin=origin)
    lines.append("")


def _render_source_derived(lines: Page, sel: "SelectionResult", event_lookup: dict[str, Any]) -> None:
    """Render SOURCE-DERIVED INFORMATION section."""
    if not sel.source_derived_events:
        return

    found = [
        event for event_id in sel.source_derived_events
        if (event := event_lookup.get(event_id)) and not _is_shown(lines, event.description, event.source_spans)
    ]
    if not found:
        return
    lines.section("source_derived", SOURCE_DERIVED_HEADER)
    lines.append("ℹ️ The following statements are derived from research, comparisons, or conclusions, in Reporter's own words:")
    lines.append("")

    whole = _without_parts([event.description for event in found])
    for event in found:
        if event.description in whole:
            whole.remove(event.description)
            lines.item(event.description, f"  • {quoted(event.description)}", certainty=event.certainty, origin=event.source_spans)

    lines.append("")


# Why NTNRT listed no event, in plain words. Any other code gets the first of these
_NOT_RECOGNIZED = "NTNRT did not recognize who did what"
_WHY_NO_EVENT = {
    "bare_role": "does not say who is meant",
    "fragment": "not a full sentence",
    "conjunction_start": "not a full sentence",
    "verb_start_no_actor": "not a full sentence",
    "accusation": "contains an accusation or a judgment",
    "characterization_in_actor": "contains an accusation or a judgment",
    "interpretive_legal": "contains an accusation or a judgment",
    "interpretive_conspiracy": "contains an accusation or a judgment",
    "no_event": "NTNRT saw no event in it",
    "no_verb": "has no verb",
    "not_listed": "NTNRT was not sure enough to list its event",
    "partly_listed": "one act of it is listed, but it tells more",
}
_NAMES_NOBODY = {"he", "she", "they", "it", "his", "her", "their", "its", "him", "them"}


def _why_no_event(code: str) -> str:
    """The code of p35 as a reason for a reader: "pronoun_start_no_named_actor:they"."""
    kind, _, word = code.partition(":")
    if kind.startswith("pronoun_start") and word in _NAMES_NOBODY:
        return "does not say who is meant"
    return _WHY_NO_EVENT.get(kind, _NOT_RECOGNIZED)


def _render_without_event(
    lines: Page,
    sel: "SelectionResult",
    events: list[Any],
    denied_segments: set[str],
    told: list[Any],
    reserved: set[str],
    segments: list[Any],
    page: Page,
) -> None:
    """
    List the sentences whose event was not clear enough, once and in full.

    `page` has all other sections. A sentence that none of them shows is listed too,
    so no sentence of the narrative is left out in silence.

    The data has them as two sections, "excerpts" and "unresolved_events", because
    programs rely on both.
    """
    left = {
        event.id: event for event in events
        if event.factuality == "asserted"  # Others: QUOTES, or with a reservation
        and not _is_shown_denial(event, denied_segments)
        and event.description not in reserved
        and not is_told(event.description, told)
        and not _is_shown(page, event.description, event.source_spans, as_a_part=True)
    }
    excerpts = [(left[event_id], code) for event_id, code in sel.narrative_excerpts if event_id in left]
    unresolved = [
        (event, event.camera_friendly_reason) for event in left.values()
        if not event.is_camera_friendly and event.camera_friendly_reason
        and not event.is_follow_up and not event.is_source_derived  # These have sections of their own
    ]

    found = [(event.description, event.source_spans, code) for event, code in [*excerpts, *unresolved]]
    with_event = {span for event in events for span in event.source_spans}
    followed_up = {span for event in events if event.id in sel.follow_up_events for span in event.source_spans}
    silent = [
        (segment.text, [segment.id], "not_listed" if segment.id in with_event else "no_event" if _has_verb(segment.text) else "no_verb")
        for segment in _not_shown(segments, told, [*(item for item, *_ in found), *_shown_words(page)], _shown_words(page, only="reservations"))
        if segment.id not in followed_up  # Listed there in other words
        and not _is_only_a_number(segment, page)
    ]
    known = [_plain(words) for words, *_ in [*found, *silent]]
    silent += [
        (segment.text, [segment.id], "partly_listed") for segment in _partly_shown(segments, told, page)
        if segment.id not in followed_up and not any(_plain(segment.text) in words for words in known)
    ]
    silent.sort(key=lambda pair: ("partly_listed", "not_listed", "no_event", "no_verb").index(pair[2]))

    by_reason: dict[str, list[str]] = {}
    printed: set[str] = set()
    for text, _, code in [*found, *silent]:
        words = " ".join(text.split())
        if words not in printed:
            printed.add(words)
            by_reason.setdefault(_why_no_event(code), []).append(words)
    if not printed:
        return

    if excerpts or silent:
        lines.section("excerpts", WITHOUT_EVENT_HEADER)
        for text, origin, code in [*((event.description, event.source_spans, code) for event, code in excerpts), *silent]:
            lines.note(text, note=_why_no_event(code), origin=origin)
    if unresolved or silent:
        lines.data_section("unresolved_events", WITHOUT_EVENT_HEADER, printed=not (excerpts or silent))
        for text, origin, code in [*((event.description, event.source_spans, code) for event, code in unresolved), *silent]:
            lines.note(text, note=_code_as_note(code), origin=origin)

    lines.append("ℹ️ NTNRT did not find a clear event in these sentences, or not all of them. Please read them.")
    lines.append("ℹ️ Every other sentence is in another section. Of a long sentence, some may still be missing")
    lines.append("   there: a detail such as the reason, or another act. Compare the report with the narrative at its end.")
    lines.append(f"ℹ️ Sentences: {len(printed)}. In Reporter's own words, by reason:")
    lines.append("")
    for reason, sentences in by_reason.items():
        lines.append(f"  [{reason}]")
        lines += [f"    - {quoted(words)}" for words in sentences]
    lines.append("")


# Sections that repeat the story or single words of it. They do not say what became of a sentence
_NO_PLACE = {
    "narrative", "timeline", "parties", "reference_data", "questions", "original_wording", "please_check",
}


def _shown_words(page: Page, only: str = "") -> list[str]:
    """What the sections of the page quote from the narrative, or one of them."""
    return [
        words for section in page.sections if section.id not in _NO_PLACE and only in ("", section.id)
        for item in section.items
        # The sentence behind an event is data only: the reader sees one act of it, not the rest
        for words in ((item.text,) if section.id in ("observed_events", "unclear_events", "reservations") else (item.text, item.sentence))
        if words
    ]


def _places(segments: list[Any], told: list[Any]) -> Iterable[tuple[Any, int, int]]:
    """Every sentence with its position in the document of the listed events; -1 if it is not in it."""
    text = told[0].doc.text if told else ""
    at = 0
    for segment in segments:
        sentence = as_parsed(segment.text)
        start = text.find(sentence, at)
        if start >= 0:
            at = start + len(sentence)
        yield segment, start, start + len(sentence) if start >= 0 else -1


def _partly_shown(segments: list[Any], told: list[Any], page: Page) -> list[Any]:
    """The sentences of which one act is listed while another stands in no section, in order."""
    words: dict[int, set[str]] = {}
    for section in page.sections:
        if section.id not in _NO_PLACE:
            for item in section.items:
                for number in item.said_in or ():
                    words.setdefault(number, set()).update(re.findall(r"\w+", f"{item.text} {item.note or ''}".lower()))
    listed = {token.idx for token in told}
    return [
        segment for segment, start, end in _places(segments, told)
        if start >= 0 and any(start <= index < end for index in listed)
        and set(verbs_not_told(start, end, told)) - words.get(page.numbers.get(segment.id, 0), set())
    ]


def _not_shown(segments: list[Any], told: list[Any], shown: list[str], clauses: list[str]) -> list[Any]:
    """
    The sentences of which no act is listed and that no section quotes, in order.

    `clauses`: those of `shown` that are a mere clause. One does not show a sentence that is much longer:
    "He hammered on my door because I pay late" is not told by "I pay late".
    """
    listed = {token.idx for token in told}
    quoted_words = {words for words in map(_plain, shown) if words.strip()}
    mere = {_plain(clause) for clause in clauses}
    left = []
    for segment, start, end in _places(segments, told):
        if any(start <= index < end for index in listed):
            continue
        words = _plain(segment.text)
        if words.strip() and not any(
            words in quote or quote in words and (quote.count(" ") > 3 and quote not in mere or 2 * len(quote) > len(words))
            for quote in quoted_words  # A single word can be from anywhere
        ):
            left.append(segment)
    return left


# "My order reference is", "Our case number with them was"
_GIVES_A_NUMBER = re.compile(r"(?:my|our|the|this) (?:[a-z]+ ){0,3}(?:number|reference|id|confirmation) (?:is|was) (?:number )?", re.IGNORECASE)


def _is_only_a_number(segment: Any, page: Page) -> bool:
    """"My case number is AB-12." REFERENCE DATA says all of it: "Case number: AB-12"."""
    text = " ".join(segment.text.split()).rstrip(".")
    start = _GIVES_A_NUMBER.match(text)
    return start is not None and any(
        item.note and item.text.casefold() == text[start.end():].casefold() and page.numbers.get(segment.id) in (item.said_in or ())
        for section in page.sections if section.id == "reference_data" for item in section.items
    )


def _has_verb(text: str) -> bool:
    from ntnrt.nlp.spacy_loader import get_nlp

    return any(token.pos_ in {"VERB", "AUX"} for token in get_nlp()(text))


def _plain(text: str) -> str:
    """Its words with one space around each, so that only whole words are found."""
    words = " ".join(re.findall(r"[^\W_]+", text.lower()))
    return f" {words} "


def _code_as_note(code: str) -> str:
    """The code as programs have always received it."""
    kind, _, word = code.partition(":")
    return {
        "bare_role": f"Actor is bare role: '{word}'",
        "characterization_in_actor": f"Actor contains characterization: '{word}'",
        "invalid_actor_label": f"Actor is not a proper noun: '{word}'",
        "no_actor_label": "No actor specified",
        "fragment": "Event is a fragment",
        "pronoun_start": "Starts with unresolved pronoun",
    }.get(kind, code)


def _render_reporter_descriptions(lines: Page, statements_by_epistemic: dict[str, Any]) -> None:
    """Render REPORTER DESCRIPTIONS section."""
    _render_statements(
        lines, "descriptions", "REPORTER DESCRIPTIONS (CHARACTERIZATIONS)",
        "⚠️ These are the reporter's subjective characterizations, not camera-friendly facts:",
        [(stmt.text, [stmt.segment_id]) for stmt in statements_by_epistemic.get('characterization', [])],
    )


def _render_quotes(lines: Page, sel: "SelectionResult", metadata: Any, entities: list[Any] | None = None) -> None:
    """Render PRESERVED QUOTES section.

    V7 FIX: Resolves pronouns to named speakers and deduplicates quotes.
    """
    if not sel.preserved_quotes and not sel.quarantined_quotes:
        return

    # Build speech_act lookup
    speech_act_lookup = {}
    if metadata and hasattr(metadata, 'speech_acts') and metadata.speech_acts:
        for sa in metadata.speech_acts:
            speech_act_lookup[sa.id] = sa
    segment_of = {span.id: span.segment_id for span in getattr(metadata, 'spans', None) or []}

    def origin(quote: Any) -> list[str]:
        return [segment_of.get(quote.source_span_id, quote.source_span_id)]

    # A speaker is only shown as resolved if the narrative names them. Pronouns
    # and roles stay visible but go to SPEAKER UNRESOLVED: choosing a name here
    # would attribute words to a specific person on a guess.
    UNNAMED_SPEAKERS = {
        'he', 'she', 'they', 'it', 'we', 'you', 'who', 'someone', 'unknown',
        'he also', 'she also', 'he then', 'she then', 'they say',
    }

    # Collect and dedupe resolved quotes
    seen_content = set()
    resolved_quotes = []
    unresolved_quotes = []  # (content, reason, segments)

    if sel.preserved_quotes:
        for quote_id in sel.preserved_quotes:
            quote = speech_act_lookup.get(quote_id)
            if quote:
                speaker = getattr(quote, 'speaker_label', None) or 'Unknown'
                verb = getattr(quote, 'speech_verb', None) or 'said'
                content = getattr(quote, 'content', '')

                # Skip if content already seen (dedup)
                content_key = content.strip().lower()[:50]  # Normalize for comparison
                if content_key in seen_content:
                    continue
                seen_content.add(content_key)

                speaker = speaker.strip()
                if speaker.lower() in {'i', 'i also', 'i then'}:
                    speaker = "Reporter"

                if speaker.lower() in UNNAMED_SPEAKERS or len(speaker) < 2 or speaker[0].islower():
                    # "The next day a man said": the day is no speaker
                    known = speaker.lower() in UNNAMED_SPEAKERS or speaker.lower().split()[-1] in PERSON_NOUNS
                    unresolved_quotes.append((content, f'speaker given only as "{speaker}"' if known else "no_speaker_attribution", origin(quote)))
                    continue

                resolved_quotes.append((speaker, verb, content, origin(quote)))

    if resolved_quotes:
        lines.section("quotes", "PRESERVED QUOTES (SPEAKER RESOLVED)")

        for speaker, verb, content, places in resolved_quotes:
            # V7.4: Normalize verbs to past tense
            if verb == 'say':
                verb = 'said'
            elif verb == 'ask':
                verb = 'asked'
            lines.item(content, f"  • {speaker} {verb}: {content}", speaker=speaker, note=verb, origin=places)

        lines.append("")

    for quote_id, reason in sel.quarantined_quotes:
        quote = speech_act_lookup.get(quote_id)
        if not quote:
            continue
        content = getattr(quote, 'content', None) or ''
        content_key = content.strip().lower()[:50]
        if content_key in seen_content:
            continue
        seen_content.add(content_key)
        unresolved_quotes.append((content, reason, origin(quote)))

    if unresolved_quotes:
        lines.section("quotes_unresolved", "QUOTES (SPEAKER UNRESOLVED)")
        lines.append("  ⚠️ The narrative does not name who said these:")
        lines.append("")

        for content, reason, places in unresolved_quotes:
            given = f" ({reason})" if " " in reason else ""  # The others are codes: nobody is named
            lines.item(content, f'  • "{content}"{given}', note=reason, origin=places)

        lines.append("")


def _claim(event: Any, told: list[Any]) -> str | None:
    """The sentence in which somebody told the narrator this, or None if nobody did or it is listed already."""
    if event.factuality != "reported" or event.certainty == "believed":  # "I believe she lied": nobody told that
        return None
    if getattr(event, "is_follow_up", False) or getattr(event, "is_source_derived", False):
        return None
    # The speaker lives in the narrator's full sentence, not necessarily in
    # the event's own words: a complement fragment ("that I had shouted at
    # her") belongs to "Karen later told HR that I had shouted at her".
    sentence = (getattr(event, "source_sentence", "") or "").strip()
    words = sentence or (getattr(event, "description", "") or "").strip()
    if not words or not is_a_claim(get_nlp()(words)):
        return None  # no speaker anywhere, or only the narrator: stays quarantined
    return None if is_told(words, told) else words


def _is_said_by_a_person(text: str) -> bool:
    """"Officer Nguyen said my headlight was out": a claim, although no act is in it. Not "the sign says"."""
    doc = get_nlp()(text)
    if not is_mainly_told(doc) or not is_a_claim(doc):
        return False
    verb = next(token for token in doc if token.dep_ == "ROOT")
    who = next((c for c in verb.children if c.dep_ == "nsubj"), None)
    # All in quotation marks: it stands under the quotes
    told = [c for c in verb.children if c.dep_ == "ccomp" and not all(is_quoted(t) or t.is_punct for t in c.subtree)]
    return who is not None and bool(told) and (
        who.lower_ in {"he", "she", "they"} or who.pos_ == "PROPN" or who.lemma_.lower() in PERSON_NOUNS)


def _render_reported_claims(
    lines: Page,
    events: list[Any],
    denied_segments: set[str],
    told: list[Any],
    segments: list[Any],
) -> set[str]:
    """Render REPORTED CLAIMS (as told to Reporter) and return the event IDs shown.

    V10: An event the narrator does not assert because somebody else said it
    ("Mia told me that her teacher grabbed her") used to land in the
    list of sentences without an event, next to genuinely broken items.
    That conflated two different things: a claim WITH a known speaker that the
    report simply had not given a home to, and an event whose actor could not
    be resolved at all. Reported speech gets its own attributed section — the
    claim is listed as what was told, not as something a camera showed — and
    the quarantine is left for events that truly could not be validated.

    Only events whose speaker is knowable are shown: the description must
    contain a speech verb with a named actor. Complement fragments ("that I
    had shouted at her") have no speaker of their own and stay quarantined.
    """
    shown: list[str] = []
    seen_sentences: dict[str, dict[str, Any]] = {}  # And its item
    items: list[dict[str, Any]] = []
    for event in events:
        if _is_shown_denial(event, denied_segments):
            continue
        words = _claim(event, told)
        if words is None or _is_shown(lines, words, event.source_spans):
            continue
        key = " ".join(words.lower().split())
        if key in seen_sentences:
            shown.append(event.id)
            seen_sentences[key]["origin"] += event.source_spans
            continue  # several fragments of one sentence: list it once
        shown.append(event.id)
        items.append({"text": words, "certainty": event.certainty, "origin": [*event.source_spans]})
        seen_sentences[key] = items[-1]

    for segment in segments:
        words = " ".join(segment.text.split())
        if segment.id in denied_segments or any(segment.id in item["origin"] for item in items):
            continue
        if _is_shown(lines, words, [segment.id]) or not _is_said_by_a_person(words):
            continue
        items.append({"text": words, "certainty": "reported", "origin": [segment.id]})
        # A clause of it needs no line of its own under SAID WITH A RESERVATION
        shown += [event.id for event in events if segment.id in event.source_spans
                  and event.factuality == "reported" and event.certainty != "believed"]
    place = {segment.id: number for number, segment in enumerate(segments)}
    items.sort(key=lambda item: min((place.get(origin, 0) for origin in item["origin"]), default=0))

    if items:
        lines.section("reported_claims", "REPORTED CLAIMS (as told to Reporter)")
        lines.append("ℹ️ What other people told the Reporter, in the Reporter's words. Not verified.")
        lines.append("")
        lines.append("  AS TOLD:")
        lines.extend(f"    • {_shorten(item['text'])}" for item in items)
        for item in items:
            lines.note(**item)
        lines.append("")

    return set(shown)


_RESERVATIONS = {
    "uncertain": "UNCERTAIN",
    "believed": "REPORTER'S BELIEF",
    "reported": "SAID BY SOMEBODY",
    "possible": "POSSIBLE, CONDITIONAL OR EXPECTED",
    "intended": "WANTED, TRIED OR UNABLE TO",
    "denied": "SAID NOT TO HAVE HAPPENED",
    "asked": "ASKED",
    "unclear": "NOT CLEAR HOW IT IS MEANT",
}
_NEEDS_ITS_SENTENCE = re.compile(r"(?:to|who|whom|whose|which|what|where|when|why|how|whether|if|this)\b", re.IGNORECASE)
# "You can reach me at 555-0173": an offer, not an event that is only possible
_CONTACT = re.compile(r"(?:you|they|anyone|anybody) (?:can|may) (?:reach|contact|call|email|phone) me\b"
                      r"|I (?:can|may) be (?:reached|contacted|called)\b", re.IGNORECASE)
_WORTH_SHOWING = {"uncertain", "believed", "reported"}  # Their deciding word helps a reader


def _is_wish(text: str) -> bool:
    """"I want a refund". What somebody wanted then is part of the story: "I wanted to leave"."""
    doc = get_nlp()(text)
    return any(
        verb.dep_ == "ROOT" and verb.lemma_.lower() in {"want", "need", "demand", "request"} and verb.tag_ in {"VBP", "VBG"}
        and any(c.dep_ == "nsubj" and c.lower_ in {"i", "we"} for c in verb.children)
        and not any(c.dep_ == "neg" or c.lower_ in {"was", "were"} for c in verb.children)
        for verb in doc
    )


def _render_reservations(
    lines: Page,
    sel: "SelectionResult",
    events: list[Any],
    denied_segments: set[str],
    told: list[Any],
    shown_reported: set[str],
    segments: list[Any],
) -> set[str]:
    """
    What the narrator does not simply state, each once and with how it was put. Returns the texts.

    The narrator's own words, because a rewritten sentence cannot carry the reservation.
    """
    groups: dict[str, dict[str, Any]] = {name: {} for name in _RESERVATIONS}
    origins: dict[tuple[str, str], list[str]] = defaultdict(list)
    elsewhere = {item.text.rstrip(".") for section in lines.sections
                 if section.id in {"denials", "reported_claims"} for item in section.items}
    elsewhere |= {" ".join(event.description.split()).rstrip(".") for event in events or [] if event.id in sel.source_derived_events}
    for event in events or []:
        if (
            event.certainty is None
            or event.id in sel.source_derived_events
            or event.id in shown_reported
            or _is_shown_denial(event, denied_segments)
            or is_told(event.description, told)
            or _CONTACT.match(event.description)
        ):
            continue
        # "who pushed me", "to open my bag" say too little without their sentence
        # So does "that my shoulder hurt", when the narrator is the one who said it, and "I pay late" of
        # "He hammered on my door because he said I pay late", which is no claim but an act
        own = (
            event.factuality == "reported" and event.certainty != "believed" and event.source_sentence
            and (is_told_by_narrator(sentence := get_nlp()(event.source_sentence)) or not is_a_claim(sentence))
        )
        whole = (own or _NEEDS_ITS_SENTENCE.match(event.description)) and event.source_sentence
        whole = " ".join((whole or "").split()).rstrip(".")
        # A long sentence would be cut short, and hide the very words it is shown for
        text = whole if 0 < len(whole) <= _SHORT else event.description
        if " ".join(text.split()).rstrip(".") not in elsewhere:
            groups[event.certainty].setdefault(text, event)
            origins[event.certainty, text] += event.source_spans
    for segment in segments:
        # "I want compensation" has no act in it, but it is as much a wish as "I want him removed"
        text = " ".join(segment.text.split()).rstrip(".")
        if segment.id not in denied_segments and text not in elsewhere and _is_wish(text):
            wish = SimpleNamespace(source_spans=[segment.id], factuality_cue=None, source_sentence=None)
            groups["intended"].setdefault(text, wish)
            origins["intended", text] = [segment.id]
    texts: set[str] = set()
    for name, found in groups.items():
        # One sentence can hold two verbs: it stands under the first heading only.
        # "If I had moved" is already in "If I had moved, he would have shot me"
        groups[name] = {
            text: event for text, event in found.items()
            if text not in texts and not any(text in other and text != other and event.source_spans == found[other].source_spans for other in found)
        }
        texts |= set(found)
    if not any(groups.values()):
        return texts

    lines.section("reservations", RESERVATIONS_HEADER)
    lines.append("ℹ️ Reporter does not simply state that these happened. The headings say how Reporter puts it,")
    lines.append("   not how likely it is.")
    lines.append("")
    for name, found in groups.items():
        if not found:
            continue
        lines.append(f"  {_RESERVATIONS[name]}:")
        for text, event in found.items():
            cue = event.factuality_cue if name in _WORTH_SHOWING else None
            if cue in {"that", "like"} or cue and cue.lower() in text.lower():
                cue = None
            behind = " ".join((event.source_sentence or "").split())
            lines.item(
                text, f"    • {quoted(_shorten(text))}" + (f' ("{cue}")' if cue else ""),
                certainty=name, note=cue, sentence=behind if behind.rstrip(".") != text.rstrip(".") else None,
                origin=origins[name, text],
            )
        lines.append("")
    return texts


def _render_timeline(
    lines: Page,
    sel: "SelectionResult",
    timeline_lookup: dict[str, Any],
    event_lookup: dict[str, Any],
    segments: list[Any] | None = None,
) -> None:
    """Render RECONSTRUCTED TIMELINE section."""
    if not sel.timeline_entries:
        return

    lines.append("─" * 70)
    lines.append("")
    lines.section("timeline", "RECONSTRUCTED TIMELINE")
    lines.append("ℹ️ In neutral wording, like the narrative below.")
    lines.append("In the order the Reporter tells them. A day heading holds until the "
                 "Reporter names another day.")
    lines.append("")

    by_id = {segment.id: segment for segment in segments or []}

    # Group by day
    entries_by_day = defaultdict(list)
    for entry_id in sel.timeline_entries:
        entry = timeline_lookup.get(entry_id)
        if entry:
            day = getattr(entry, 'day_offset', 0) or 0
            entries_by_day[day].append(entry)

    # Render each day
    for day_offset in sorted(entries_by_day.keys()):
        day_entries = entries_by_day[day_offset]

        if day_offset == 0:
            day_label = "INCIDENT DAY (Day 0)"
        elif day_offset == 1:
            day_label = "NEXT DAY (Day 1)"
        else:
            day_label = f"DAY {day_offset}"

        lines.append(f"  ┌─── {day_label} ───")
        lines.append("  │")

        for entry in day_entries:
            event = event_lookup.get(entry.event_id) if entry.event_id else None
            desc = getattr(event, 'description', entry.event_id or 'Unknown') if event else entry.event_id or 'Unknown'

            # V7.4: Clean up attribution markers in timeline descriptions
            if desc and '-- reporter' in desc.lower():
                # Skip entries with heavy attribution (not useful in timeline)
                continue

            source = next((by_id[span] for span in event.source_spans if span in by_id and desc in by_id[span].text), None) if event else None
            neutral = in_neutral_words(desc, source) if source else desc

            time_info = ""
            relative = entry.relative_time or ""
            if relative.lower() in {"then", "while", "during", "meanwhile"}:
                relative = ""  # Order, not time
            when = [w for w in (entry.date, entry.absolute_time, relative) if w]
            if when:
                time_info = f"[{', '.join(when)}] "

            lines.item(
                neutral, f"  │  {time_info}{_shorten(neutral)}",
                group=f"day_{day_offset}", when=", ".join(when) or None,
                sentence=" ".join(source.text.split()) if source and neutral != desc else None,
                origin=event.source_spans if event else [],
            )

        lines.append("  │")

    lines.append("  └─────────────────────────────")
    lines.append("")
    lines.append(f"  📊 Timeline: {len(sel.timeline_entries)} events")
    lines.append("")


def _render_investigation_questions(
    lines: Page,
    time_gaps: list[Any],
    atomic_statements: list[Any],
    events: list[Any],
) -> None:
    """Render INVESTIGATION QUESTIONS section.

    V7: Auto-generates follow-up questions for investigators based on
    time gaps, statements, and events.
    """
    try:
        from ntnrt.v6.questions import generate_all_questions

        question_set = generate_all_questions(
            time_gaps=time_gaps,
            atomic_statements=atomic_statements,
            events=events,
        )

        if question_set.total_count > 0:
            lines.append("─" * 70)
            lines.append("")
            lines.section("questions", "INVESTIGATION QUESTIONS")
            lines.append("Auto-generated questions for investigator follow-up:")
            lines.append("")

            # Priority icons
            priority_icons = {
                'critical': '🔴',
                'high': '🟠',
                'medium': '🟡',
                'low': '⚪',
            }

            # Show critical and high priority questions
            shown = 0
            for q in question_set.questions:
                if shown >= 10:
                    remaining = question_set.total_count - shown
                    if remaining > 0:
                        lines.append(f"  ... and {remaining} more questions (see full report)")
                    break

                priority_val = q.priority.value if hasattr(q.priority, 'value') else str(q.priority)
                icon = priority_icons.get(priority_val, '○')
                category_val = q.category.value if hasattr(q.category, 'value') else str(q.category)

                lines.append(f"  {icon} [{priority_val.upper()}] {category_val.replace('_', ' ').title()}")
                lines.append(f"     {q.text}")
                if q.related_text:
                    excerpt = shorten(q.related_text, 50)
                    lines.append(f"     Context: \"{excerpt}\"")
                lines.append("")
                shown += 1

            # Summary
            lines.append(f"  📊 Question Summary: {question_set.total_count} total")
            if question_set.critical_count > 0:
                lines.append(f"      🔴 Critical: {question_set.critical_count}")
            if question_set.high_count > 0:
                lines.append(f"      🟠 High Priority: {question_set.high_count}")
            lines.append("")
    except ImportError:
        pass  # V6 questions module not available
    except Exception:
        # Don't crash render if question generation fails
        pass


# =============================================================================
# V7 / Stage 3: NEW SECTION RENDERERS
# =============================================================================

def _render_items_discovered(lines: Page, metadata: Any) -> None:
    """V7 / Stage 3: Render ITEMS DISCOVERED section from p38 extraction."""
    # Items are stored in ctx.discovered_items by p38
    discovered_items = getattr(metadata, 'discovered_items', None)
    if not discovered_items:
        return

    lines.section("items_discovered", "ITEMS DISCOVERED (as claimed by Reporter)")
    lines.append("  ℹ️ Items Reporter states were found during search.")
    lines.append("  Status: Reporter's account only. No seizure/inventory records attached.")
    lines.append("")

    # Group by category
    categories: dict[str, list[Any]] = {}
    for item in discovered_items:
        cat = getattr(item, 'category', 'other')
        if cat not in categories:
            categories[cat] = []
        categories[cat].append(item)

    CATEGORY_LABELS = {
        'personal_effects': 'PERSONAL EFFECTS',
        'work_items': 'WORK-RELATED ITEMS',
        'valuables': 'VALUABLES/CURRENCY',
        'contraband': 'CONTRABAND (as claimed)',
        'unspecified_substances': '❓ UNSPECIFIED SUBSTANCES (Requires Clarification)',
        'weapons': 'WEAPONS (as claimed)',
        'other': 'OTHER ITEMS',
    }

    for cat, items in categories.items():
        label = CATEGORY_LABELS.get(cat, cat.upper())
        lines.append(f"  {label}:")
        for item in items:
            desc = getattr(item, 'description', str(item))
            if cat == 'unspecified_substances':
                lines.item(desc, f'    • "{desc}" — term is ambiguous', group=cat, note="term is ambiguous", origin=item.segment_ids)
            else:
                lines.item(desc, f"    • {desc}", group=cat, origin=item.segment_ids)
        lines.append("")

    lines.append("")


def _render_self_reported_v2(lines: Page, sel: "SelectionResult", statement_lookup: dict[str, Any]) -> None:
    """V7 / Stage 3: Render 5 SELF-REPORTED subsections using SelectionResult fields."""
    sections = [
        ('acute_state', 'SELF-REPORTED STATE (ACUTE)', 'During incident'),
        ('injury_state', 'SELF-REPORTED STATE (INJURY)', 'Physical injuries reported'),
        ('psychological_state', 'SELF-REPORTED STATE (PSYCHOLOGICAL)', 'Emotional/psychological impact'),
        ('socioeconomic_impact', 'SELF-REPORTED STATE (SOCIOECONOMIC)', 'Economic/livelihood impact'),
        ('general_self_report', 'SELF-REPORTED STATE (GENERAL)', 'General self-report'),
    ]

    SELF_REPORTED = {
        'acute_state': 'acute', 'injury_state': 'injury', 'psychological_state': 'psychological',
        'socioeconomic_impact': 'socioeconomic', 'general_self_report': 'general',
    }

    for field_name, title, desc in sections:
        stmt_ids = getattr(sel, field_name, [])
        if not stmt_ids:
            continue

        _render_statements(lines, f"state_{SELF_REPORTED[field_name]}", title, f"  ℹ️ {desc}", [
            (stmt.text, [stmt.segment_id]) for stmt_id in stmt_ids
            # V7.5: Pass stmt for NLP-based completeness detection
            if (stmt := statement_lookup.get(stmt_id)) and _is_meaningful_text(stmt.text, stmt)
        ])


def _render_legal_allegations(lines: Page, sel: "SelectionResult", statement_lookup: dict[str, Any]) -> None:
    """V7 / Stage 3: Render LEGAL ALLEGATIONS section."""
    claims = [stmt for stmt_id in sel.legal_allegations if (stmt := statement_lookup.get(stmt_id))]
    _render_statements(
        lines, "legal_allegations", "LEGAL ALLEGATIONS (Reporter's claims)",
        "  ⚠️ These are legal claims made by the Reporter, not established facts:",
        [(stmt.text, [stmt.segment_id]) for stmt in claims if _is_meaningful_text(stmt.text, stmt)],
    )


def _render_inferences(lines: Page, sel: "SelectionResult", statement_lookup: dict[str, Any]) -> None:
    """V7 / Stage 3: Render REPORTER INFERENCES section."""
    _render_statements(
        lines, "inferences", "REPORTER INFERENCES",
        "  ⚠️ These are conclusions drawn by the Reporter, not direct observations:",
        _statements(sel.inferences, statement_lookup),
    )


def _render_interpretations(lines: Page, sel: "SelectionResult", statement_lookup: dict[str, Any]) -> None:
    """V7 / Stage 3: Render REPORTER INTERPRETATIONS section."""
    _render_statements(
        lines, "interpretations", "REPORTER INTERPRETATIONS",
        "  ⚠️ These are the Reporter's interpretations of others' mental states or intentions:",
        _statements(sel.interpretations, statement_lookup),
    )


def _render_contested(lines: Page, sel: "SelectionResult", statement_lookup: dict[str, Any]) -> None:
    """V7 / Stage 3: Render CONTESTED ALLEGATIONS section."""
    _render_statements(
        lines, "contested_allegations", "CONTESTED ALLEGATIONS",
        "  ⚠️ These claims involve conspiracy or systemic allegations requiring verification:",
        _statements(sel.contested_allegations, statement_lookup),
    )


def _render_medical_findings_v2(lines: Page, sel: "SelectionResult", statement_lookup: dict[str, Any]) -> None:
    """V7 / Stage 3: Render MEDICAL FINDINGS using SelectionResult."""
    if not sel.medical_findings:
        return

    found: list[tuple[str, str]] = []
    for stmt_id in sel.medical_findings:
        stmt = statement_lookup.get(stmt_id)
        if stmt:
            text = getattr(stmt, 'text', str(stmt))
            # V7.4: Clean up attribution markers
            clean_text = re.sub(r'-- reporter [^-]+ --', '', text).strip()
            clean_text = re.sub(r'  +', ' ', clean_text)
            if clean_text and not _is_shown(lines, clean_text, [stmt.segment_id]):
                found.append((clean_text, stmt.segment_id))
    if not found:
        return
    lines.section("medical_findings", "MEDICAL FINDINGS (as reported by Reporter)")
    lines.append("  ℹ️ Medical provider statements cited by Reporter")
    lines.append("  Status: Cited (no medical record attached)")
    lines.append("")
    for text, segment_id in found:
        lines.item(text, origin=[segment_id])
    lines.append("")


def _admin_actions(sel: "SelectionResult", statement_lookup: dict[str, Any]) -> list[tuple[str, list[str]]]:
    """The administrative actions in Reporter's own words, and the segments of each."""
    actions = [stmt for stmt_id in sel.admin_actions if (stmt := statement_lookup.get(stmt_id))]
    origins: dict[str, list[str]] = defaultdict(list)
    for stmt in actions:
        origins[re.sub(r"\s+(?=[.!?]$)", "", stmt.text)].append(stmt.segment_id)
    texts = _without_parts([
        re.sub(r"\s+(?=[.!?]$)", "", stmt.text) for stmt in actions
        # "to file a formal complaint" is only a part of what was done
        if stmt.epistemic_type != "legal_claim_admin" or _is_meaningful_text(stmt.text, stmt)
    ])
    return [(text, origins[text]) for text in texts]


def _render_admin_actions(lines: Page, actions: list[tuple[str, list[str]]]) -> None:
    """V7 / Stage 3: Render ADMINISTRATIVE ACTIONS section."""
    actions = [(text, origin) for text, origin in actions if not _is_shown(lines, text, origin)]
    if not actions:
        return

    lines.section("administrative_actions", ADMINISTRATIVE_HEADER)
    lines.append("  ℹ️ Administrative or procedural actions, in Reporter's own words:")
    lines.append("")

    for text, origin in actions:
        lines.item(text, f"  • {quoted(text)}", origin=origin)

    lines.append("")


# =============================================================================
# HELPER FUNCTIONS
# =============================================================================

_SHORT = 80

# "Allegedly" can sound like doubt, above all about somebody who was hurt
ALLEGEDLY_NOTE = (
    'ℹ️ "Allegedly" means: the Reporter says so. It expresses neither doubt nor confirmation.'
)


def _shorten(text: str, limit: int = _SHORT) -> str:
    """Cut at a word, visibly: "February 1st, 2" would look like a date."""
    if len(text) <= limit:
        return text
    return text[:limit].rsplit(" ", 1)[0].rstrip(" ,;") + " …"


def _get_role_display(entity: Any) -> str:
    """What the narrative says this person is, or "" if it does not say."""
    relation = getattr(entity, 'relation', None)
    if relation:
        return f"Reporter's {relation}"
    role = getattr(entity, 'role', 'unknown')
    if hasattr(role, 'value'):
        role = role.value
    if role in {'unknown', 'subject', 'authority', 'other', 'witness'}:
        return ""
    if role == 'officer':
        return "Officer"  # "Subject" would say that the complaint is about them
    return str(role).replace('_', ' ').title()


def _date_vagueness(value: str) -> int:
    """0 for a full date, 1 for a day, 2 for anything vaguer ("last Saturday")."""
    if re.search(r"\b\d{4}\b", value) and re.search(r"\d{1,2}(?!\d)", value):
        return 0
    return 1 if re.search(r"\b\d{1,2}(?:st|nd|rd|th)?\b", value) else 2


_TITLES = {"officer", "deputy", "sergeant", "sgt", "detective", "lieutenant", "lt", "captain", "constable", "corporal",
           "trooper", "inspector", "sheriff", "chief", "agent", "nurse", "doctor", "dr", "reporter"}


def is_unnamed(entity: Any) -> bool:
    """ "The security guard", "Reporter's brother"."""
    label = entity.label or ""
    return label.startswith("Reporter's ") or label[:1].islower()


def _party(lines: Page, entity: Any, group: str) -> None:
    role = _get_role_display(entity)
    if (entity.label or "").split(" ")[0].lower().strip(".") in _TITLES and not getattr(entity, "relation", None):
        role = ""  # "Officer Trent" says it already
    if is_unnamed(entity):
        owner = getattr(entity, "of", None)
        role = "; ".join(filter(None, ["not named", owner and f"{owner}'s {entity.label.removeprefix('the ')}"]))
    if getattr(entity, 'is_witness', False):
        role = "; ".join(filter(None, [role, "witness, according to Reporter"]))
    line = f"    • {entity.label} ({role})" if role else f"    • {entity.label}"
    lines.item(entity.label or "", line, group=group, note=role or None, origin=entity.named_in)


def _deduplicate(items: list[str]) -> list[str]:
    """Remove duplicate strings, keeping order."""
    seen = set()
    result = []
    for item in items:
        if item.lower() not in seen:
            seen.add(item.lower())
            result.append(item)
    return result
