"""
Epistemic Type Taxonomy — Shared Contract

This module defines the epistemic types used throughout the pipeline.
It serves as the single source of truth between:
- p27_epistemic_tag.py (classification)
- p55_select.py (routing)
- structured_v2.py (rendering)

The taxonomy uses a hierarchical naming convention:
- Top-level types: "direct_event", "self_report", "inference", etc.
- Sub-types: "legal_claim_attorney", "state_injury", etc.

Routing uses PREFIX MATCHING:
- "legal_claim_*" → routes to legal_allegations, except "legal_claim_admin"
- "state_*" → routes to appropriate state bucket
"""



# =============================================================================
# ROUTING TABLE: Epistemic Type → SelectionResult Field
# =============================================================================

# Maps epistemic_type prefixes to SelectionResult field names
# Uses startswith() matching so "legal_claim_attorney" → "legal_allegations"

EPISTEMIC_TO_SELECTION_FIELD: dict[str, str | None] = {
    # Self-reported states (fine-grained)
    "state_acute": "acute_state",
    "state_injury": "injury_state",
    "state_psychological": "psychological_state",
    "state_socioeconomic": "socioeconomic_impact",
    "self_report": "general_self_report",

    # Legal/claims (prefix-matched)
    "legal_claim_admin": "admin_actions",  # "I filed a complaint" claims nothing
    "legal_claim": "legal_allegations",  # Catches legal_claim_attorney, legal_claim_direct, etc.

    # Reporter opinions/inferences
    "characterization": "characterizations",
    "inference": "inferences",
    "interpretation": "interpretations",
    "conspiracy_claim": "contested_allegations",

    # Document-sourced
    "medical_finding": "medical_findings",
    "admin_action": "admin_actions",

    # Events (routed separately via event classification)
    "direct_event": None,  # Handled by event routing
    "quote": None,         # Handled by quote routing

    # Not routed to statement sections
    "third_party": None,
    "narrative_glue": None,
    "unknown": None,
}


def get_selection_field(epistemic_type: str) -> str | None:
    """
    Get the SelectionResult field for a given epistemic_type.

    Uses prefix matching: "legal_claim_attorney" → "legal_allegations"

    Returns None if the type shouldn't be routed to statement sections.
    """
    if not epistemic_type:
        return None

    # Try exact match first
    if epistemic_type in EPISTEMIC_TO_SELECTION_FIELD:
        return EPISTEMIC_TO_SELECTION_FIELD[epistemic_type]

    # Try prefix match (for sub-types like legal_claim_attorney)
    for prefix, field in EPISTEMIC_TO_SELECTION_FIELD.items():
        if epistemic_type.startswith(prefix):
            return field

    return None


# =============================================================================
# DISPLAY NAMES (for rendering)
# =============================================================================

EPISTEMIC_DISPLAY_NAMES: dict[str, str] = {
    "state_acute": "Acute State (During Incident)",
    "state_injury": "Physical Injury",
    "state_psychological": "Psychological State",
    "state_socioeconomic": "Socioeconomic Impact",
    "self_report": "General Self-Report",

    "legal_claim": "Legal Allegation",
    "legal_claim_direct": "Direct Legal Allegation",
    "legal_claim_attorney": "Attorney Opinion",
    "legal_claim_causation": "Causation Claim",
    "legal_claim_admin": "Administrative Finding",

    "characterization": "Subjective Characterization",
    "inference": "Intent/Motive Inference",
    "interpretation": "Interpretation",
    "conspiracy_claim": "Contested Allegation",

    "medical_finding": "Medical Finding",
    "admin_action": "Administrative Action",

    "direct_event": "Direct Event",
    "quote": "Quote",
    "third_party": "Third-Party Report",
    "narrative_glue": "Narrative Glue",
    "unknown": "Unknown",
}


# =============================================================================
# VALIDATION: All types that should be routed
# =============================================================================

ROUTABLE_TYPES = [k for k, v in EPISTEMIC_TO_SELECTION_FIELD.items() if v is not None]

# Types that are handled by separate routing (events, quotes)
SEPARATELY_ROUTED = ["direct_event", "quote", "third_party"]

# Types that are intentionally not rendered
IGNORED_TYPES = ["narrative_glue", "unknown"]
