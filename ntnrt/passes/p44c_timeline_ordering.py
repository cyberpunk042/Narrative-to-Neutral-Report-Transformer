"""
p44c_timeline_ordering — Build ordered timeline from temporal data.

V6 Timeline Reconstruction: Stage 3

This pass builds TimelineEntry objects from events and statements,
ordering them using temporal expressions and relations.

Algorithm:
1. Create timeline entries for each event
2. Use temporal expressions for absolute positioning
3. Use temporal relations for relative ordering
4. Handle multi-day narratives with day_offset
5. Assign sequence numbers and link relations

Design decisions:
- Events are the primary timeline items
- Atomic statements can also be included if linked to events
- Multi-day support through day_offset field
- Within a day, the order in which the Reporter tells it
"""

import re
from datetime import date, timedelta

from ntnrt.core.context import TransformContext
from ntnrt.core.logging import get_pass_logger
from ntnrt.ir.enums import (
    TemporalExpressionType,
    TimeSource,
)
from ntnrt.ir.schema_v0_1 import (
    Event,
    TemporalExpression,
    TimelineEntry,
)
from ntnrt.passes.p44b_temporal_relations import event_span

log = get_pass_logger("p44c_timeline_ordering")

PASS_NAME = "p44c_timeline_ordering"


# =============================================================================
# Day Offset Patterns
# =============================================================================

# Patterns that indicate transition to the next day
NEXT_DAY_PATTERNS = [
    re.compile(r'\b(?:next|following)\s+(?:day|morning|afternoon|evening|night)\b', re.I),
]

# Patterns with explicit day offset
DAY_OFFSET_PATTERNS = [
    (re.compile(r'\btwo\s+days?\s+later\b', re.I), 2),
    (re.compile(r'\bthree\s+days?\s+later\b', re.I), 3),
    (re.compile(r'\bfour\s+days?\s+later\b', re.I), 4),
    (re.compile(r'\bfive\s+days?\s+later\b', re.I), 5),
    (re.compile(r'\b(\d+)\s+days?\s+later\b', re.I), -1),  # -1 = extract from match
    (re.compile(r'\ba\s+week\s+later\b', re.I), 7),
    (re.compile(r'\bmonth\s+later\b', re.I), 30),
    (re.compile(r'\bthree\s+months?\s+later\b', re.I), 90),
]


# "for six years", "within ten minutes": how long, not when
_DURATION = re.compile(r"\b(?:years?|months?|weeks?|days?|hours?|minutes?|seconds?)\s*$", re.I)
_SENTENCE_END = re.compile(r"(?<!\b[ap]\.m)[.!?][\"')]*\s+(?=[\"'(]?[A-Z])|\n\s*\n")


def _says_when(expr: TemporalExpression) -> bool:
    if expr.anchor_type == "duration":
        return False
    has_anchor = expr.normalized_value or expr.anchor_type
    return bool(has_anchor) or not _DURATION.search(expr.original_text)


def _assign_expressions(
    events: list[Event], expressions: list[TemporalExpression], ctx: TransformContext, text: str
) -> dict[str, list[TemporalExpression]]:
    """
    Give each time expression to the one event it dates.

    That is the event whose words contain it, else the nearest one in the same
    sentence. An expression never dates another sentence: in "I left. Two days
    later I was suspended", two days later is not when the Reporter left.
    """
    spans = {e.id: span for e in events if (span := event_span(e, ctx))}
    assigned: dict[str, list[TemporalExpression]] = {}

    for expr in expressions:
        if not _says_when(expr):
            continue
        best: tuple[tuple[int, int], str] | None = None
        for event_id, (start, end) in spans.items():
            if start <= expr.start_char and expr.end_char <= end:
                rank = (0, end - start)
            elif expr.end_char <= start and not _SENTENCE_END.search(text[expr.end_char:start + 1]):
                rank = (1, start - expr.end_char)
            elif end <= expr.start_char and not _SENTENCE_END.search(
                text[end:expr.start_char + 1]
            ):
                rank = (2, expr.start_char - end)
            else:
                continue
            if best is None or rank < best[0]:
                best = (rank, event_id)
        if best:
            assigned.setdefault(best[1], []).append(expr)

    return assigned


def _compute_day_offset(expr: TemporalExpression, current_day: int, text: str) -> int:
    """Compute day offset from a temporal expression."""
    if not expr:
        return current_day

    lower_text = expr.original_text.lower()

    # Check for next day
    if any(pattern.search(lower_text) for pattern in NEXT_DAY_PATTERNS):
        return current_day + 1

    # Check for explicit day offsets
    for pattern, offset in DAY_OFFSET_PATTERNS:
        match = pattern.search(lower_text)
        if match:
            if offset == -1:  # Extract from regex
                try:
                    offset = int(match.group(1))
                except (IndexError, ValueError):
                    offset = 1
            return current_day + offset

    return current_day


def _normalize_time_for_sort(normalized_time: str | None) -> int:
    """Convert normalized ISO time to minutes from midnight for sorting."""
    if not normalized_time:
        return 9999  # Unknown times sort last within day

    # Parse T23:30:00 format
    match = re.match(r'T(\d{2}):(\d{2})', normalized_time)
    if match:
        hour = int(match.group(1))
        minute = int(match.group(2))
        return hour * 60 + minute

    return 9999


def build_timeline_ordering(ctx: TransformContext) -> TransformContext:
    """
    Build ordered timeline entries from events and temporal data.

    This pass:
    1. Creates TimelineEntry for each event
    2. Links to temporal expressions
    3. Computes day_offset for multi-day narratives
    4. Assigns sequence numbers
    5. Links temporal relations
    """
    text = ctx.normalized_text or " ".join(s.text for s in ctx.segments)
    expressions = ctx.temporal_expressions
    relationships = ctx.temporal_relationships
    events = ctx.events

    if not events:
        log.info("no_events", pass_name=PASS_NAME, message="No events to order")
        ctx.add_trace(PASS_NAME, "skipped", after="No events")
        return ctx

    timeline_entries: list[TimelineEntry] = []
    entry_counter = 0
    current_day_offset = 0

    # Map event_id -> relationship IDs involving that event
    event_relations: dict[str, list[str]] = {}
    for rel in relationships:
        if rel.source_id not in event_relations:
            event_relations[rel.source_id] = []
        event_relations[rel.source_id].append(rel.id)
        if rel.target_id not in event_relations:
            event_relations[rel.target_id] = []
        event_relations[rel.target_id].append(rel.id)

    # =========================================================================
    # Phase 1: Create timeline entries for each event
    # =========================================================================

    assigned = _assign_expressions(events, expressions, ctx, text)
    first_date: date | None = None  # The date of day 0

    for event in events:
        normalized_time = None
        normalized_date = None
        absolute_time = None
        date_str = None
        relative_time = None
        time_source = TimeSource.INFERRED
        confidence = 0.5
        temporal_expression_id = None

        for expr in assigned.get(event.id, []):
            temporal_expression_id = temporal_expression_id or expr.id

            if expr.type == TemporalExpressionType.TIME and expr.normalized_value:
                normalized_time = expr.normalized_value
                absolute_time = expr.original_text
                time_source = TimeSource.EXPLICIT
                confidence = 0.9

            elif expr.type == TemporalExpressionType.DATE and expr.normalized_value:
                normalized_date = expr.normalized_value
                date_str = expr.original_text
                time_source = TimeSource.EXPLICIT
                confidence = max(confidence, 0.85)
                try:
                    day = date.fromisoformat(normalized_date)
                except ValueError:  # "13/45/2025"
                    continue
                if first_date is None:
                    first_date = day - timedelta(days=current_day_offset)
                elif day >= first_date:
                    current_day_offset = (day - first_date).days

            elif expr.type in (TemporalExpressionType.RELATIVE, TemporalExpressionType.DURATION):
                relative_time = relative_time or expr.original_text
                if time_source is TimeSource.INFERRED:
                    time_source = TimeSource.RELATIVE
                    confidence = 0.7
                current_day_offset = _compute_day_offset(expr, current_day_offset, text)

        # Create the entry
        entry = TimelineEntry(
            id=f"tl_{entry_counter:04d}",
            event_id=event.id,
            temporal_expression_id=temporal_expression_id,
            day_offset=current_day_offset,
            normalized_time=normalized_time,
            normalized_date=normalized_date,
            absolute_time=absolute_time,
            date=date_str,
            relative_time=relative_time,
            sequence_order=entry_counter,  # Initial order = narrative order
            time_source=time_source,
            temporal_relation_ids=event_relations.get(event.id, []),
            time_confidence=confidence,
        )
        timeline_entries.append(entry)
        entry_counter += 1

    # =========================================================================
    # Phase 2: Compute final sequence order
    # =========================================================================

    # By day, then as told. Clock times are shown but do not reorder: most events
    # have none, and sorting the few that do put "released at 2 AM" before the arrest.
    def sort_key(entry: TimelineEntry) -> tuple[int, int]:
        return (entry.day_offset, entry.sequence_order)

    # Sort and reassign sequence numbers
    timeline_entries.sort(key=sort_key)
    for new_order, entry in enumerate(timeline_entries):
        entry.sequence_order = new_order

    # =========================================================================
    # Phase 3: Build before/after links (legacy compatibility)
    # =========================================================================

    for i, entry in enumerate(timeline_entries):
        if i > 0:
            entry.after_entry_ids = [timeline_entries[i - 1].id]
        if i < len(timeline_entries) - 1:
            entry.before_entry_ids = [timeline_entries[i + 1].id]

    # =========================================================================
    # Phase 4: Estimate minutes from start
    # =========================================================================

    # For events with explicit times, we can calculate offset
    first_time = None
    for entry in timeline_entries:
        if entry.normalized_time and entry.day_offset == 0:
            first_time = _normalize_time_for_sort(entry.normalized_time)
            break

    if first_time is not None:
        for entry in timeline_entries:
            if entry.normalized_time:
                entry_time = _normalize_time_for_sort(entry.normalized_time)
                # Add day offset in minutes (24 * 60 = 1440 per day)
                entry.estimated_minutes_from_start = (
                    (entry.day_offset * 1440) + entry_time - first_time
                )

    # Store results
    ctx.timeline = timeline_entries

    # Log summary
    by_day: dict[str, int] = {}
    for e in timeline_entries:
        day_key = f"day_{e.day_offset}"
        by_day[day_key] = by_day.get(day_key, 0) + 1

    with_explicit = sum(1 for e in timeline_entries if e.time_source == TimeSource.EXPLICIT)
    with_relative = sum(1 for e in timeline_entries if e.time_source == TimeSource.RELATIVE)

    log.info(
        "timeline_ordered",
        pass_name=PASS_NAME,
        channel="TEMPORAL",
        total_entries=len(timeline_entries),
        by_day=by_day,
        with_explicit_time=with_explicit,
        with_relative_time=with_relative,
    )

    ctx.add_trace(
        PASS_NAME,
        "timeline_ordered",
        after=f"{len(timeline_entries)} entries ({by_day}), {with_explicit} explicit, {with_relative} relative",
    )

    return ctx
