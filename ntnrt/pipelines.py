"""
The pipelines: which passes make a report, and in what order.

- ``default``: the full report
- ``structured_only``: the same analysis, for the "official document" view
- ``raw``: basic neutralization only

Every pipeline belongs to a **version**. Versions live side by side: a request
names one (``Options.pipeline_version``), and the run record says which made
the report. Today every pipeline is version 1 — the design in
``docs/future/MultiOutputMode.md``: V1 stays until its coverage feels strong;
a version 2 appears only when a fundamental flaw justifies rerouting parts of
the pipeline to it. A version is never added by a ordinary rules change: those
move the rules fingerprint, not the version.
"""

from __future__ import annotations

from collections.abc import Callable

from ntnrt.core.engine import Engine, PassFn, Pipeline
from ntnrt.passes import (
    annotate_context,
    augment_ir,
    build_ir,
    classify_atomic,
    classify_statements,
    cleanup_punctuation,
    decompose,
    evaluate_policy,
    extract_entities,
    extract_events,
    extract_identifiers,
    link_provenance,
    normalize,
    package,
    render,
    segment,
    tag_spans,
)
from ntnrt.passes.p27_epistemic_tag import tag_epistemic
from ntnrt.passes.p27b_attribute_statements import attribute_statements
from ntnrt.passes.p35_classify_events import classify_events
from ntnrt.passes.p36_resolve_quotes import resolve_quotes  # V7/Stage 1
from ntnrt.passes.p38_extract_items import extract_items  # V7/Stage 1
from ntnrt.passes.p42_coreference import resolve_coreference
from ntnrt.passes.p43_resolve_actors import resolve_actors
from ntnrt.passes.p44_timeline_v6 import build_enhanced_timeline as build_timeline
from ntnrt.passes.p46_group_statements import group_statements
from ntnrt.passes.p48_classify_evidence import classify_evidence
from ntnrt.passes.p54_find_witnesses import find_witnesses
from ntnrt.passes.p55_select import select as select_atoms
from ntnrt.passes.p72_safety_scrub import safety_scrub
from ntnrt.passes.p90_render_structured import render_structured
from ntnrt.policy.engine import DEFAULT_PROFILE
from ntnrt.policy.loader import clear_cache

PROFILES = ("standard", "law_enforcement", "housing", "base")

# The pipeline versions that exist. One today, by design.
PIPELINE_VERSIONS = ("1",)
CURRENT_PIPELINE_VERSION = "1"

DEFAULT_PASSES: list[PassFn] = [
    normalize,
    segment,
    tag_spans,
    annotate_context,     # Sets context (including quotes)
    classify_statements,  # Uses context for classification
    decompose,            # NEW: Decompose into atomic statements
    tag_epistemic,        # V4 ALPHA: Tag epistemic metadata
    attribute_statements, # V4 ALPHA: Transform/aberrate dangerous content
    classify_atomic,      # NEW: Classify atomic statements
    link_provenance,      # NEW: Link interpretations to sources
    extract_identifiers,
    extract_entities,     # Phase 4: Entity Extraction
    extract_events,       # Phase 4: Event Extraction
    classify_events,      # V7/Stage 0: Event Classification
    resolve_quotes,       # V7/Stage 1: Quote speaker resolution
    extract_items,        # V7/Stage 1: Items extraction
    build_ir,
    resolve_coreference,  # v3: Link pronouns to entities (for chains)
    resolve_actors,       # V5: Replace pronouns with entity names
    build_timeline,       # v3: Order events temporally
    group_statements,     # v3: Cluster related statements
    classify_evidence,    # v3: Classify evidence types
    evaluate_policy,
    find_witnesses,       # Who the narrator says saw it
    select_atoms,         # V7/Stage 2: Select atoms for output sections
    augment_ir,
    render,
    render_structured,    # V7/Stage 3: Render structured output from SelectionResult
    safety_scrub,         # V4 ALPHA: Final safety scrub of rendered text
    cleanup_punctuation,  # Fix punctuation artifacts
    package,
]

# The original v1 pipeline: no atomic decomposition, provenance linking or
# entity and event extraction. Fast, and useful to compare v1 with v2.
RAW_PASSES: list[PassFn] = [
    normalize,
    segment,
    tag_spans,
    annotate_context,
    classify_statements,
    extract_identifiers,    # YES - extract dates, locations, badges, etc.
    # NO decompose, classify_atomic, link_provenance
    # NO extract_entities, extract_events
    build_ir,
    evaluate_policy,
    augment_ir,
    render,                # YES - render neutral output
    cleanup_punctuation,   # YES - fix punctuation
    package,               # YES - package output
]

STRUCTURED_PASSES: list[PassFn] = [
    normalize,
    segment,
    tag_spans,
    annotate_context,
    classify_statements,
    decompose,
    tag_epistemic,         # V4: Set epistemic_type for observation split
    classify_atomic,
    link_provenance,
    extract_identifiers,
    extract_entities,
    extract_events,
    classify_events,       # V7/Stage 1: Classify events (camera-friendly, follow-up, etc.)
    resolve_quotes,        # V7/Stage 1: Quote speaker resolution
    extract_items,         # V7/Stage 1: Items extraction
    build_ir,
    resolve_coreference,   # V5: Link pronouns to entities (for chains)
    resolve_actors,        # V5: Replace pronouns with entity names
    build_timeline,        # V6: Enhanced timeline with gap detection
    group_statements,      # V5: Semantic grouping
    classify_evidence,     # V5: Evidence classification
    evaluate_policy,
    find_witnesses,        # Who the narrator says saw it
    select_atoms,          # V7/Stage 2: Select atoms for output sections
    augment_ir,
    render,                # YES - render neutral output (prose)
    render_structured,     # V7/Stage 3: Render structured report using SelectionResult
    safety_scrub,          # V7: Article agreement + cleanup
    cleanup_punctuation,   # YES - fix punctuation
    package,               # YES - package output
]

PIPELINES: dict[str, Pipeline] = {
    "default": Pipeline("default", "Default NTNRT Pipeline", DEFAULT_PASSES),
    "raw": Pipeline("raw", "Raw NTNRT Pipeline (v1 Simple)", RAW_PASSES),
    "structured_only": Pipeline("structured_only", "Structured Pipeline (v2 Full)", STRUCTURED_PASSES),
}

# Which version every registered pipeline belongs to. When a version 2 exists,
# it registers its own pipelines under ids like "default@2" and this mapping
# grows; nothing here guesses.
PIPELINE_VERSION_OF: dict[str, str] = {name: CURRENT_PIPELINE_VERSION for name in PIPELINES}


def pipeline_for(version: str, name: str) -> Pipeline:
    """
    The pipeline ``name`` as it exists in version ``version``.

    Raises:
        KeyError: No such version, or that version has no pipeline by that name.
    """
    if version not in PIPELINE_VERSIONS:
        raise KeyError(f"Unknown pipeline version {version!r}. Choose one of: {', '.join(PIPELINE_VERSIONS)}")
    if PIPELINE_VERSION_OF.get(name) != version:
        raise KeyError(f"Pipeline {name!r} does not exist in version {version!r}")
    return PIPELINES[name]


def _setup(engine: Engine, pipeline_id: str, profile: str) -> None:
    clear_cache()
    engine.profile = profile
    engine.register_pipeline(PIPELINES[pipeline_id])


def setup_default_pipeline(engine: Engine, profile: str = DEFAULT_PROFILE) -> None:
    """Load the rules afresh and register the full pipeline."""
    _setup(engine, "default", profile)


def setup_raw_pipeline(engine: Engine, profile: str = DEFAULT_PROFILE) -> None:
    """Load the rules afresh and register the simple v1 pipeline."""
    _setup(engine, "raw", profile)


def setup_structured_only_pipeline(engine: Engine, profile: str = DEFAULT_PROFILE) -> None:
    """Load the rules afresh and register the "official document" pipeline."""
    _setup(engine, "structured_only", profile)


PIPELINE_SETUPS: dict[str, Callable[..., None]] = {
    "default": setup_default_pipeline,
    "raw": setup_raw_pipeline,
    "structured_only": setup_structured_only_pipeline,
}
