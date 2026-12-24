"""
IR Enums — All semantic labels, roles, and codes.

No stringly-typed constants scattered across passes.
"""

from enum import StrEnum

# ============================================================================
# Phase 1: Statement Classification
# ============================================================================

class StatementType(StrEnum):
    """
    Classification of statement epistemic status.

    This tells us HOW the narrator knows what they're claiming:
    - OBSERVATION: Directly witnessed ("I saw him grab me")
    - CLAIM: Asserted without explicit witness ("He grabbed me")
    - INTERPRETATION: Inference/opinion ("He wanted to hurt me")
    - QUOTE: Direct speech preserved verbatim
    """

    OBSERVATION = "observation"      # "I saw/heard/felt..."
    CLAIM = "claim"                  # Assertion without explicit witness
    INTERPRETATION = "interpretation"  # Inference, opinion, intent
    QUOTE = "quote"                  # Direct speech
    UNKNOWN = "unknown"              # Unable to classify


class SpanLabel(StrEnum):
    """Semantic labels for spans."""

    # Factual content
    OBSERVATION = "observation"
    ACTION = "action"
    STATEMENT = "statement"

    # Interpretive content (flagged, not removed)
    INTERPRETATION = "interpretation"
    INFERENCE = "inference"
    EMOTIONAL = "emotional"

    # Structural
    TEMPORAL = "temporal"
    SPATIAL = "spatial"
    REFERENCE = "reference"

    # Problematic (require attention)
    LEGAL_CONCLUSION = "legal_conclusion"
    INTENT_ATTRIBUTION = "intent_attribution"
    INFLAMMATORY = "inflammatory"

    # Uncertain
    AMBIGUOUS = "ambiguous"
    UNKNOWN = "unknown"


class SegmentContext(StrEnum):
    """
    High-level context classification for segments.

    This tells downstream passes HOW to interpret content,
    enabling context-aware transformation decisions.
    """

    # Speech contexts
    DIRECT_QUOTE = "direct_quote"          # Exact words spoken (must preserve)
    REPORTED_SPEECH = "reported_speech"    # Paraphrased speech

    # Legal/Accusation contexts
    CHARGE_DESCRIPTION = "charge"          # "charged me with X" - preserve X
    ACCUSATION = "accusation"              # "accused me of X" - preserve X
    OFFICIAL_REPORT = "official_report"    # Police report language

    # Physical description
    PHYSICAL_FORCE = "physical_force"      # Observable physical actions
    PHYSICAL_ATTEMPT = "physical_attempt"  # "tried to move/say/breathe"
    INJURY_DESCRIPTION = "injury"          # Description of injuries

    # Narrator contexts
    EMOTIONAL_IMPACT = "emotional"         # Narrator's emotional state
    TIMELINE = "timeline"                  # Temporal sequence
    OBSERVATION = "observation"            # Factual observation
    INTERPRETATION = "interpretation"      # Narrator's interpretation

    # Meta contexts
    CREDIBILITY_ASSERTION = "credibility"  # "I swear I'm telling the truth"
    SARCASM = "sarcasm"                    # Detected sarcasm/irony

    # M3: Meta-detection contexts
    ALREADY_NEUTRAL = "already_neutral"    # No biased language detected
    OPINION_ONLY = "opinion_only"          # No verifiable facts
    AMBIGUOUS = "ambiguous"                # Unclear references
    CONTRADICTS_PREVIOUS = "contradiction" # Conflicts with earlier statement

    # Neutral
    NEUTRAL = "neutral"                    # Already neutral content
    UNKNOWN = "unknown"


class EntityRole(StrEnum):
    """
    Roles entities play in a narrative.

    V4: Expanded taxonomy for proper role classification.
    Replaces the oversimplified AUTHORITY/WITNESS dichotomy.
    """

    # The narrator
    REPORTER = "reporter"                # The person telling the narrative (I/me/my)

    # Law enforcement involved in incident
    SUBJECT_OFFICER = "subject_officer"  # Officer(s) being described/complained about
    SUPERVISOR = "supervisor"            # Sergeants, commanding officers
    WITNESS_OFFICIAL = "witness_official"  # Other officers present but not subjects

    # Civilians
    WITNESS_CIVILIAN = "witness_civilian"  # Third-party civilian observers
    BYSTANDER = "bystander"               # Present but minimal involvement

    # Professional roles
    MEDICAL_PROVIDER = "medical_provider" # Doctors, nurses, EMTs, therapists
    LEGAL_COUNSEL = "legal_counsel"       # Attorneys, public defenders
    INVESTIGATOR = "investigator"         # IA detectives, oversight investigators
    WORKPLACE_CONTACT = "workplace_contact"  # Managers, coworkers

    # Entities mentioned but not actors
    SUBJECT = "subject"                   # Deprecated: use specific role
    INSTITUTION = "institution"           # Organizations (use EntityType.ORGANIZATION)

    # Backward compatibility aliases (DEPRECATED - use specific roles)
    AUTHORITY = "authority"               # DEPRECATED: Use SUBJECT_OFFICER/SUPERVISOR/INVESTIGATOR
    WITNESS = "witness"                   # DEPRECATED: Use WITNESS_CIVILIAN/WITNESS_OFFICIAL
    OBJECT = "object"                     # DEPRECATED

    # Fallback
    OTHER = "other"
    UNKNOWN = "unknown"


class Participation(StrEnum):
    """
    V5: When/how an entity participated in the events.

    This separates incident participants from post-incident professionals
    and people merely mentioned in the narrative.
    """

    # Present at the incident scene
    INCIDENT = "incident"
    # Examples: Reporter, Officers Jenkins/Rodriguez/Williams, Marcus Johnson, Patricia Chen

    # Involved after the incident (professional capacity)
    POST_INCIDENT = "post_incident"
    # Examples: Dr. Foster (ER), Detective Monroe (IA), Dr. Thompson (therapist), Attorney Walsh

    # Mentioned but not present (reference/verification)
    MENTIONED_ONLY = "mentioned"
    # Examples: Sarah Mitchell (manager for verification), robbery suspect (description)

    UNKNOWN = "unknown"


class EntityType(StrEnum):
    """
    What kind of entity this is.

    V4: Added BADGE_NUMBER as distinct type, and FACILITY separate from LOCATION.
    """

    PERSON = "person"               # Named individuals
    ORGANIZATION = "organization"   # Departments, foundations, divisions
    FACILITY = "facility"           # Hospitals, police stations, cafes
    LOCATION = "location"           # Geographic locations (streets, corners)
    VEHICLE = "vehicle"             # Cars, patrol cars
    BADGE_NUMBER = "badge_number"   # Identifier attached to an officer
    OBJECT = "object"               # Physical objects
    UNKNOWN = "unknown"


class IdentifierType(StrEnum):
    """Types of identifiers that can be extracted."""

    NAME = "name"
    BADGE_NUMBER = "badge_number"
    EMPLOYEE_ID = "employee_id"
    VEHICLE_PLATE = "vehicle_plate"
    LOCATION = "location"
    DATE = "date"
    TIME = "time"
    OTHER = "other"


# ============================================================================
# V6: Timeline Reconstruction
# ============================================================================

class AllenRelation(StrEnum):
    """
    V6: Allen's 13 temporal interval relations.

    Complete algebra for reasoning about how time intervals relate.
    Used for precise timeline reconstruction and multi-narrative comparison.

    See: Allen, J.F. (1983) "Maintaining Knowledge about Temporal Intervals"
    """

    # Basic ordering (most common in narratives)
    BEFORE = "before"               # A ends before B starts (A ─── B)
    AFTER = "after"                 # A starts after B ends (B ─── A)

    # Adjacent (no gap between)
    MEETS = "meets"                 # A ends exactly when B starts (A───B)
    MET_BY = "met_by"               # A starts exactly when B ends (B───A)

    # Overlapping
    OVERLAPS = "overlaps"           # A starts first, ends during B
    OVERLAPPED_BY = "overlapped_by" # A starts during B, ends after B

    # Containment
    DURING = "during"               # A is entirely within B
    CONTAINS = "contains"           # A entirely contains B

    # Shared start
    STARTS = "starts"               # A and B start together, A ends first
    STARTED_BY = "started_by"       # A and B start together, B ends first

    # Shared end
    FINISHES = "finishes"           # A and B end together, A starts after B
    FINISHED_BY = "finished_by"     # A and B end together, B starts after A

    # Identical
    EQUALS = "equals"               # A and B have identical intervals

    # Uncertainty
    UNKNOWN = "unknown"

    def display_label(self, simplified: bool = True) -> str:
        """Get display label, optionally simplified to 7 relations."""
        if not simplified:
            return self.value.replace('_', ' ')

        # Collapse 13 → 7 for simplified display
        DISPLAY_MAP = {
            'before': 'then',
            'after': 'before',
            'meets': 'immediately before',
            'met_by': 'immediately after',
            'overlaps': 'overlapping with',
            'overlapped_by': 'overlapping with',
            'during': 'during',
            'contains': 'during',
            'starts': 'starting with',
            'started_by': 'starting with',
            'finishes': 'ending with',
            'finished_by': 'ending with',
            'equals': 'at the same time as',
            'unknown': '(timing unclear)',
        }
        return DISPLAY_MAP.get(self.value, self.value)

    def inverse(self) -> "AllenRelation":
        """Get the inverse relation (swap A and B)."""
        INVERSE_MAP = {
            'before': AllenRelation.AFTER,
            'after': AllenRelation.BEFORE,
            'meets': AllenRelation.MET_BY,
            'met_by': AllenRelation.MEETS,
            'overlaps': AllenRelation.OVERLAPPED_BY,
            'overlapped_by': AllenRelation.OVERLAPS,
            'during': AllenRelation.CONTAINS,
            'contains': AllenRelation.DURING,
            'starts': AllenRelation.STARTED_BY,
            'started_by': AllenRelation.STARTS,
            'finishes': AllenRelation.FINISHED_BY,
            'finished_by': AllenRelation.FINISHES,
            'equals': AllenRelation.EQUALS,
            'unknown': AllenRelation.UNKNOWN,
        }
        return INVERSE_MAP.get(self.value, AllenRelation.UNKNOWN)


class TemporalExpressionType(StrEnum):
    """
    V6: Types of temporal expressions (TIMEX3-inspired).

    Classifies what kind of time reference was extracted.
    """

    DATE = "date"           # Specific date: "January 10th, 2026"
    TIME = "time"           # Specific time: "11:30 PM"
    DATETIME = "datetime"   # Combined: "January 10th at 11:30 PM"
    DURATION = "duration"   # Length of time: "20 minutes", "three hours"
    RELATIVE = "relative"   # Relative reference: "the next day", "later"
    SET = "set"             # Recurring: "every night", "weekly"
    VAGUE = "vague"         # Imprecise: "morning", "later that night"


class TimeSource(StrEnum):
    """
    V6: How confident we are about a timeline placement.

    Indicates the source of temporal information.
    """

    EXPLICIT = "explicit"       # Stated directly: "At 11:30 PM"
    RELATIVE = "relative"       # Inferred from marker: "then", "after that"
    INFERRED = "inferred"       # From narrative order only
    DOCUMENT = "document"       # From document metadata
    CORROBORATED = "corroborated"  # Confirmed by multiple sources


class TimeGapType(StrEnum):
    """
    V6: Classification of gaps between timeline entries.

    Used for investigation question generation.
    """

    EXPLAINED = "explained"             # Gap has a marker: "20 minutes later"
    UNEXPLAINED = "unexplained"         # Gap with no marker (needs investigation)
    DAY_BOUNDARY = "day_boundary"       # Gap crosses to next day
    UNCERTAIN = "uncertain"             # Can't determine gap size
    NONE = "none"                       # No significant gap


class RelationEvidence(StrEnum):
    """
    V6: What evidence supports a temporal relation.

    Tracks why we believe two events have a particular relation.
    """

    EXPLICIT_MARKER = "explicit_marker"   # "then", "after that", "while"
    TIME_COMPARISON = "time_comparison"   # Compared absolute times
    NARRATIVE_ORDER = "narrative_order"   # Order in text (fallback)
    INFERRED = "inferred"                 # Logical inference


class EventType(StrEnum):
    """
    Types of events that can be extracted.

    V4: Expanded with structured event types for law enforcement contexts.
    """

    # Physical actions
    ACTION = "action"                    # Generic action
    APPROACH = "approach"                # Officer approached
    PHYSICAL_RESTRAINT = "physical_restraint"  # Grabbed, pushed, slammed
    SEARCH = "search"                    # Searched pockets, vehicle
    HANDCUFF = "handcuff"                # Handcuffing
    RELEASE = "release"                  # Released from custody

    # Verbal
    VERBAL = "verbal"                    # Generic verbal
    VERBAL_COMMAND = "verbal_command"    # "Stop!", "Get down!"
    VERBAL_THREAT = "verbal_threat"      # Threatening statement
    VERBAL_QUESTION = "verbal_question"  # Asked a question

    # Witness actions
    WITNESS_RECORDING = "witness_recording"      # Bystander recording
    WITNESS_INTERVENTION = "witness_intervention"  # Bystander spoke up

    # Procedural
    ARREST = "arrest"                    # Formal arrest
    COMPLAINT_FILED = "complaint_filed"  # Filed complaint
    INVESTIGATION = "investigation"      # Investigation action
    DISPOSITION = "disposition"          # Investigation outcome

    # Medical
    MEDICAL_TREATMENT = "medical_treatment"  # Hospital/doctor visit
    INJURY_DOCUMENTATION = "injury_documentation"  # Injuries documented

    # Movement
    MOVEMENT = "movement"                # Movement/travel
    VEHICLE_STOP = "vehicle_stop"        # Traffic stop

    # Other
    OBSERVATION = "observation"
    STATE_CHANGE = "state_change"
    UNKNOWN = "unknown"


class SpeechActType(StrEnum):
    """Types of speech acts."""

    STATEMENT = "statement"
    COMMAND = "command"
    QUESTION = "question"
    THREAT = "threat"
    UNKNOWN = "unknown"


class UncertaintyType(StrEnum):
    """Types of uncertainty."""

    AMBIGUOUS_REFERENCE = "ambiguous_reference"
    MISSING_CONTEXT = "missing_context"
    LOW_CONFIDENCE = "low_confidence"
    CONTRADICTORY = "contradictory"
    INCOMPLETE = "incomplete"


class PolicyAction(StrEnum):
    """Actions a policy rule can take."""

    ACCEPT = "accept"
    FLAG = "flag"
    TRANSFORM = "transform"
    MODIFY = "modify"
    STRIP = "strip"
    REMOVE = "remove"
    PRESERVE = "preserve"
    REFUSE = "refuse"
    WARN = "warn"


class DiagnosticLevel(StrEnum):
    """Diagnostic severity levels."""

    ERROR = "error"
    WARNING = "warning"
    INFO = "info"


class TransformStatus(StrEnum):
    """Overall transformation status."""

    SUCCESS = "success"
    PARTIAL = "partial"
    REFUSED = "refused"
    ERROR = "error"


# ============================================================================
# Phase 3: Semantic Understanding (v3)
# ============================================================================

class MentionType(StrEnum):
    """
    How an entity is mentioned in text.

    Used by coreference resolution to track different forms of reference
    to the same entity across the narrative.
    """

    PROPER_NAME = "proper_name"    # Full name: "Officer Jenkins"
    PRONOUN = "pronoun"            # Personal pronoun: "he", "she", "they"
    DESCRIPTOR = "descriptor"      # Descriptive phrase: "the officer", "the man"
    TITLE = "title"                # Title/partial name: "Jenkins", "the sergeant"
    POSSESSIVE = "possessive"      # Possessive reference: "his", "her", "my"


class GroupType(StrEnum):
    """
    Semantic category of a statement group.

    Groups cluster related atomic statements for coherent presentation.
    Each group has a clear semantic purpose.
    """

    ENCOUNTER = "encounter"              # Events during the incident
    WITNESS_ACCOUNT = "witness_account"  # Third party's observations
    MEDICAL = "medical"                  # Medical treatment, documented injuries
    OFFICIAL = "official"                # Official records, complaints, investigations
    EMOTIONAL = "emotional"              # Psychological/emotional impact
    BACKGROUND = "background"            # Context before the incident
    AFTERMATH = "aftermath"              # Events after the incident
    QUOTE = "quote"                      # Direct speech preserved
    UNKNOWN = "unknown"


class EvidenceType(StrEnum):
    """
    Source and reliability classification of evidence.

    Enables assessment of how reliable a statement is based on
    its provenance and corroboration.
    """

    # Direct evidence (highest reliability)
    DIRECT_WITNESS = "direct_witness"  # Reporter directly saw/heard/felt
    PHYSICAL = "physical"              # Physical evidence (injuries, damage)
    DOCUMENTARY = "documentary"        # Official documents, medical records

    # Indirect evidence (medium reliability)
    REPORTED = "reported"              # Someone told the reporter
    VIDEO_AUDIO = "video_audio"        # Recorded but not by reporter

    # Interpretive (lower reliability)
    INFERENCE = "inference"            # Reporter's conclusion/interpretation
    OPINION = "opinion"                # Reporter's opinion

    UNKNOWN = "unknown"


# ============================================================================
# V4: Forbidden Phrases for Neutral Layer
# ============================================================================

# These patterns MUST trigger INTENT_ATTRIBUTION classification
INTENT_ATTRIBUTION_PATTERNS = [
    r"clearly (looking for|wanting|trying to|ready to)",
    r"obviously (wanted|didn't care|enjoying)",
    r"(wanted|intended|meant) to (inflict|hurt|harm|damage|kill)",
    r"(enjoyed?|enjoying|relished?) (my |the )?(suffering|pain|fear)",
    r"looking for trouble",
    r"ready to (shoot|attack|assault|hurt)",
    r"it was (obvious|clear) they were",
]

# These patterns trigger LEGAL_CHARACTERIZATION
LEGAL_CHARACTERIZATION_PATTERNS = [
    r"racial profiling",
    r"police brutality",
    r"civil rights violation",
    r"excessive force",
    r"false imprisonment",
    r"obstruction of justice",
    r"witness intimidation",
    r"illegal (arrest|search|seizure|assault)",
]

# These patterns trigger NARRATIVE_GLUE (can be discarded)
NARRATIVE_GLUE_PATTERNS = [
    r"^it all started",
    r"^out of nowhere",
    r"^the next thing I knew",
    r"^suddenly",
    r"which proves",
    r"which shows",
    r"this is (clearly|obviously)",
]
