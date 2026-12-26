"""
ntnrt.core.context — Pipeline execution context.

This module defines the two core data structures that carry state through
the NTNRT transformation pipeline:

- ``TransformRequest``: Immutable input to the pipeline. Holds the raw text,
  an auto-generated request ID, and optional metadata.

- ``TransformContext``: Mutable working state threaded through every pipeline
  pass. Accumulates IR artefacts (segments, spans, entities, events, speech
  acts, timeline entries, etc.), and the final rendered output. Each pass reads any prior field and
  mutates only the fields it owns.

Typical flow::

    request = TransformRequest(text="Officer Jenkins reported...")
    ctx     = TransformContext.from_request(request)
    ctx     = some_pass(ctx)
    result  = ctx.to_result()   # → TransformResult (pydantic, serialisable)
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any
from uuid import uuid4

from ntnrt.core.ids import new_id
from ntnrt.ir.enums import TransformStatus
from ntnrt.ir.people import People
from ntnrt.ir.schema_v0_1 import (
    CoreferenceChain,
    Diagnostic,
    Entity,
    Event,
    EvidenceClassification,
    Identifier,
    Mention,
    PolicyDecision,
    ReportSection,
    Segment,
    SemanticSpan,
    SpeechAct,
    StatementGroup,
    TemporalExpression,
    TemporalRelationship,
    TimeGap,
    TimelineEntry,
    TraceEntry,
    TransformResult,
    UncertaintyMarker,
)


@dataclass
class TransformRequest:
    """Input to the transformation pipeline."""

    text: str
    request_id: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)
    # Replace names, badge numbers and other identifiers (see ntnrt.nlp.clean_report)
    clean_report: bool = False
    # With a clean report: which kinds of details to replace, see ntnrt/nlp/clean_report.py.
    # None: names and numbers, and nothing about them is kept
    detail_choices: dict[str, str] | None = None
    # Also return what was found, in TransformResult.details
    keep_details: bool = False
    phones: dict[str, str] = field(default_factory=dict)  # Set by the clean report: stand-ins for phone numbers, and their labels
    # Which rules to use. None: the profile the engine was set up with
    profile: str | None = None

    def __post_init__(self) -> None:
        if self.request_id is None:
            self.request_id = str(uuid4())


@dataclass
class TransformContext:
    """
    Mutable context passed through pipeline passes.

    Each pass may read all fields but should only mutate
    the fields it is responsible for.
    """

    # Input
    request: TransformRequest
    raw_text: str
    normalized_text: str = ""

    # IR components (populated by passes)
    segments: list[Segment] = field(default_factory=list)
    spans: list[SemanticSpan] = field(default_factory=list)
    identifiers: list[Identifier] = field(default_factory=list)
    entities: list[Entity] = field(default_factory=list)
    people: People = field(default_factory=People)  # Who each "he" is, settled once
    events: list[Event] = field(default_factory=list)
    speech_acts: list[SpeechAct] = field(default_factory=list)
    uncertainty: list[UncertaintyMarker] = field(default_factory=list)
    policy_decisions: list[PolicyDecision] = field(default_factory=list)

    # Atomic statements from p26_decompose
    # Each segment is decomposed into one or more atomic statements
    atomic_statements: list[Any] = field(default_factory=list)  # list[AtomicStatement]

    # v3: Semantic Understanding
    mentions: list[Mention] = field(default_factory=list)
    coreference_chains: list[CoreferenceChain] = field(default_factory=list)
    statement_groups: list[StatementGroup] = field(default_factory=list)
    timeline: list[TimelineEntry] = field(default_factory=list)
    evidence_classifications: list[EvidenceClassification] = field(default_factory=list)

    # V6: Enhanced Timeline Reconstruction
    temporal_expressions: list[TemporalExpression] = field(default_factory=list)
    temporal_relationships: list[TemporalRelationship] = field(default_factory=list)
    time_gaps: list[TimeGap] = field(default_factory=list)

    # Trace and diagnostics
    trace: list[TraceEntry] = field(default_factory=list)
    diagnostics: list[Diagnostic] = field(default_factory=list)
    steps: list[str] = field(default_factory=list)
    sections: list[ReportSection] = field(default_factory=list)

    # Sentences in another language (ntnrt/passes/other_language.py)
    set_aside: list[Any] = field(default_factory=list)  # list[SetAside]

    # Output
    rendered_text: str | None = None
    status: TransformStatus = TransformStatus.SUCCESS

    # Internal
    start_time: datetime = field(default_factory=datetime.now)

    # V6: Invariant check results for reporting
    invariant_results: list[Any] = field(default_factory=list)

    # V7 / Stage 1: Items allegedly discovered (populated by p38_extract_items)
    discovered_items: list[Any] = field(default_factory=list)

    # =========================================================================
    # V7 / Stage 2: Selection Layer
    # =========================================================================
    # Selection result stores which atoms are selected for which output sections
    # Populated by p55_select pass, read by renderer
    selection_result: Any = None  # Optional[SelectionResult] - lazy import to avoid circular

    # =========================================================================
    # Selection Helpers
    # =========================================================================

    def get_event_by_id(self, event_id: str) -> Event | None:
        """Get an event by ID."""
        for event in self.events:
            if event.id == event_id:
                return event
        return None

    @classmethod
    def from_request(cls, request: TransformRequest) -> TransformContext:
        """Create a context from a transform request."""
        return cls(
            request=request,
            raw_text=request.text,
        )

    def add_trace(self, pass_name: str, action: str, **kwargs: Any) -> None:
        """Add a trace entry."""
        self.trace.append(
            TraceEntry(
                id=new_id("trace"),
                timestamp=datetime.now(),
                pass_name=pass_name,
                action=action,
                before=kwargs.get("before"),
                after=kwargs.get("after"),
                affected_ids=kwargs.get("affected_ids", []),
            )
        )

    def add_diagnostic(
        self,
        level: str,
        code: str,
        message: str,
        source: str,
        affected_ids: list[str] | None = None,
    ) -> None:
        """Add a diagnostic message."""
        from ntnrt.ir.enums import DiagnosticLevel

        self.diagnostics.append(
            Diagnostic(
                id=new_id("diag"),
                level=DiagnosticLevel(level),
                code=code,
                message=message,
                source=source,
                affected_ids=affected_ids or [],
            )
        )

    def to_result(self) -> TransformResult:
        """Convert context to final TransformResult."""
        duration_ms = (datetime.now() - self.start_time).total_seconds() * 1000
        return TransformResult(
            request_id=self.request.request_id or str(uuid4()),
            timestamp=self.start_time,
            processing_duration_ms=duration_ms,
            # Core IR
            segments=self.segments,
            spans=self.spans,
            identifiers=self.identifiers,
            entities=self.entities,
            events=self.events,
            speech_acts=self.speech_acts,
            atomic_statements=self.atomic_statements,
            # v3: Semantic Understanding
            mentions=self.mentions,
            coreference_chains=self.coreference_chains,
            statement_groups=self.statement_groups,
            timeline=self.timeline,
            evidence_classifications=self.evidence_classifications,
            # V6: Enhanced Timeline
            temporal_expressions=self.temporal_expressions,
            temporal_relationships=self.temporal_relationships,
            time_gaps=self.time_gaps,
            # Metadata
            uncertainty=self.uncertainty,
            policy_decisions=self.policy_decisions,
            trace=self.trace,
            diagnostics=self.diagnostics,
            steps=self.steps,
            # Output
            rendered_text=self.rendered_text,
            sections=self.sections,
            status=self.status,
        )
