"""Passes — Pipeline stages for NTNRT transformation."""

from ntnrt.passes.p00_normalize import normalize
from ntnrt.passes.p10_segment import segment
from ntnrt.passes.p20_tag_spans import tag_spans
from ntnrt.passes.p22_classify_statements import classify_statements
from ntnrt.passes.p25_annotate_context import annotate_context
from ntnrt.passes.p26_decompose import decompose
from ntnrt.passes.p27_classify_atomic import classify_atomic
from ntnrt.passes.p28_link_provenance import link_provenance
from ntnrt.passes.p30_extract_identifiers import extract_identifiers
from ntnrt.passes.p32_extract_entities import extract_entities
from ntnrt.passes.p33_resolve_text_coref import resolve_text_coreference  # V9: Early coref
from ntnrt.passes.p34_extract_events import extract_events
from ntnrt.passes.p35_classify_events import classify_events  # V7: Event classification
from ntnrt.passes.p36_resolve_quotes import resolve_quotes  # V7: Quote speaker resolution
from ntnrt.passes.p38_extract_items import extract_items  # V7: Items extraction
from ntnrt.passes.p40_build_ir import build_ir
from ntnrt.passes.p42_coreference import resolve_coreference
from ntnrt.passes.p43_resolve_actors import resolve_actors
from ntnrt.passes.p50_policy import evaluate_policy
from ntnrt.passes.p60_augment_ir import augment_ir
from ntnrt.passes.p70_render import render
from ntnrt.passes.p72_safety_scrub import safety_scrub
from ntnrt.passes.p75_cleanup_punctuation import cleanup_punctuation
from ntnrt.passes.p76_llm_review import llm_review
from ntnrt.passes.p80_package import package

__all__ = [
    "normalize",
    "segment",
    "tag_spans",
    "classify_statements",
    "annotate_context",
    "decompose",
    "classify_atomic",
    "link_provenance",
    "extract_identifiers",
    "extract_entities",
    "resolve_text_coreference",  # V9: Early coref
    "extract_events",
    "classify_events",  # V7: Event classification
    "resolve_quotes",  # V7: Quote speaker resolution
    "extract_items",  # V7: Items extraction
    "build_ir",
    "resolve_coreference",
    "resolve_actors",
    "evaluate_policy",
    "augment_ir",
    "render",
    "safety_scrub",
    "llm_review",
    "cleanup_punctuation",
    "package",
]

