"""
Pass 35 — Event Classification

V7 / Stage 1: Event classification using Policy Engine rules.

This pass classifies events with:
- is_camera_friendly + confidence + reason + source
- is_follow_up
- is_fragment
- is_source_derived
- contains_quote
- contains_interpretive
- neutralized_description

Uses PolicyEngine classification rules (CLASSIFY, DISQUALIFY, DETECT, STRIP).
All patterns are defined in YAML files under _classification/.
"""

import re

from ntnrt.core.context import TransformContext
from ntnrt.core.logging import get_pass_logger
from ntnrt.ir.enums import EntityType
from ntnrt.nlp.observed_events import ACCUSATION_VERBS
from ntnrt.policy.engine import get_policy_engine

PASS_NAME = "p35_classify_events"
log = get_pass_logger(PASS_NAME)


# =============================================================================
# Verb Conjugation Helper
# =============================================================================

# Irregular verbs: base -> past
IRREGULAR_VERBS = {
    'be': 'was', 'am': 'was', 'is': 'was', 'are': 'were',
    'begin': 'began', 'break': 'broke', 'bring': 'brought',
    'build': 'built', 'buy': 'bought', 'catch': 'caught',
    'choose': 'chose', 'come': 'came', 'do': 'did',
    'drink': 'drank', 'drive': 'drove', 'eat': 'ate',
    'fall': 'fell', 'feel': 'felt', 'find': 'found',
    'freeze': 'froze', 'get': 'got', 'give': 'gave',
    'go': 'went', 'grab': 'grabbed', 'have': 'had',
    'hear': 'heard', 'hit': 'hit', 'hold': 'held',
    'jump': 'jumped', 'keep': 'kept', 'know': 'knew',
    'leave': 'left', 'lose': 'lost', 'make': 'made',
    'put': 'put', 'read': 'read', 'run': 'ran',
    'say': 'said', 'see': 'saw', 'search': 'searched',
    'send': 'sent', 'set': 'set', 'sit': 'sat',
    'slam': 'slammed', 'speak': 'spoke', 'stand': 'stood',
    'take': 'took', 'tell': 'told', 'think': 'thought',
    'throw': 'threw', 'twist': 'twisted', 'understand': 'understood',
    'walk': 'walked', 'write': 'wrote', 'yell': 'yelled',
    # Added: more common verbs
    'attack': 'attacked', 'start': 'started', 'pull': 'pulled',
    'push': 'pushed', 'step': 'stepped', 'record': 'recorded',
}


def _conjugate_past_tense(verb: str) -> str:
    """
    Conjugate verb to past tense.

    Handles:
    - Single verbs: run -> ran
    - Phrasal verbs: run over -> ran over, come out -> came out

    Uses irregular verb lookup first, then applies regular -ed rules.
    """
    if not verb:
        return verb

    verb = verb.strip()

    # Handle phrasal verbs (e.g., "run over", "come out")
    parts = verb.split()
    if len(parts) > 1:
        # Conjugate only the main verb (first word)
        main_verb = parts[0]
        particle = ' '.join(parts[1:])
        conjugated_main = _conjugate_past_tense(main_verb)
        return f"{conjugated_main} {particle}"

    verb_lower = verb.lower()

    # Already past tense (common forms)
    if verb_lower.endswith('ed') or verb_lower in {'went', 'came', 'ran', 'saw', 'took', 'got', 'had', 'said', 'made', 'froze', 'gave'}:
        return verb

    # Check irregular
    if verb_lower in IRREGULAR_VERBS:
        return IRREGULAR_VERBS[verb_lower]

    # Regular conjugation
    if verb_lower.endswith('e'):
        return verb_lower + 'd'
    elif verb_lower.endswith('y') and len(verb_lower) > 2 and verb_lower[-2] not in 'aeiou':
        return verb_lower[:-1] + 'ied'
    elif len(verb_lower) > 2 and verb_lower[-1] not in 'aeiouwxy' and verb_lower[-2] in 'aeiou' and verb_lower[-3] not in 'aeiou':
        # Double final consonant (stop -> stopped)
        return verb_lower + verb_lower[-1] + 'ed'
    else:
        return verb_lower + 'ed'


def _depronounalise(text: str, actor_label: str) -> str:
    """Rewrite the narrator's pronouns in a description to Reporter labels.

    Content-first: the description's own words are kept verbatim (complements,
    locations, second clauses and all); only the narrator's point of view is
    re-expressed. "I refused to sign it" -> "Reporter refused to sign it".
    Other people's pronouns are left alone: the actor's name is known, but the
    description may legitimately contain "her office", "his coat" and so on.
    """
    result = text
    # Possessives and object pronouns of the narrator first (longest first so
    # "myself" is not eaten by "my").
    result = re.sub(r"\bI\s+myself\b", "Reporter", result, flags=re.IGNORECASE)
    result = re.sub(r"\bmyself\b", "Reporter", result, flags=re.IGNORECASE)
    result = re.sub(r"\bmy\b", "Reporter's ", result, flags=re.IGNORECASE)
    result = re.sub(r"\bme\b", "Reporter", result, flags=re.IGNORECASE)
    # Sentence-initial "I" -> "Reporter"; elsewhere "I" is the narrator too.
    result = re.sub(r"\bI\b", "Reporter", result)
    # "our/us/we" only when the narrator is the referent; in these narratives
    # first-person plural is always the narrator (and their side), so the
    # neutral report keeps the attribution: "Reporter and ...".
    result = re.sub(r"\bwe\b", "Reporter", result, flags=re.IGNORECASE)
    result = re.sub(r"\bus\b", "Reporter", result, flags=re.IGNORECASE)
    result = re.sub(r"\bour\b", "Reporter's ", result, flags=re.IGNORECASE)
    # "Reporter have worked" -> "Reporter has worked": first-person agreement
    # does not carry over to the third-person label.
    result = re.sub(r"\bReporter have\b", "Reporter has", result)
    result = re.sub(r"\bReporter are\b", "Reporter is", result)
    result = re.sub(r"\bReporter were\b", "Reporter was", result)
    result = re.sub(r"\bReporter was working\b", "Reporter was working", result)
    # Tidy double spaces from the possessive rewrites.
    result = re.sub(r"\s{2,}", " ", result).strip()
    return result


def classify_events(ctx: TransformContext) -> TransformContext:
    """
    Classify events for camera-friendliness and other properties.

    V7 / Stage 1: Uses PolicyEngine classification rules.
    """
    if not ctx.events:
        log.debug("no_events", message="No events to classify")
        return ctx

    engine = get_policy_engine(ctx.request.profile)

    camera_friendly_count = 0
    disqualified_count = 0

    listed_people = {
        entity.label
        for entity in ctx.entities
        if entity.type == EntityType.PERSON and entity.label
    }

    for event in ctx.events:
        # Get description to classify
        text = event.description or ""

        # Start with optimistic defaults
        event.is_camera_friendly = True
        event.camera_friendly_confidence = 0.9
        event.camera_friendly_reason = "passed_all_rules"
        event.camera_friendly_source = PASS_NAME
        event.is_fragment = False
        event.is_follow_up = False
        event.is_source_derived = False
        event.contains_quote = False
        event.contains_interpretive = False

        # =====================================================================
        # Step 1: Apply classification rules from PolicyEngine
        # =====================================================================

        classification_results = engine.apply_classification_rules(text, "event")

        for result in classification_results:
            field = result["field"]
            value = result["value"]
            reason = result["reason"]
            confidence = result["confidence"]

            # Handle is_camera_friendly specially
            if field == "is_camera_friendly" and not value:
                event.is_camera_friendly = False
                event.camera_friendly_confidence = confidence
                event.camera_friendly_reason = reason

                # Also set category flags based on reason
                if "conjunction" in reason or "verb_start" in reason:
                    event.is_fragment = True
                elif "follow_up" in reason:
                    event.is_follow_up = True
                elif "source_derived" in reason:
                    event.is_source_derived = True

            # Handle boolean detection flags
            elif field == "contains_quote" and value:
                event.contains_quote = True
            elif field == "contains_interpretive" and value:
                event.contains_interpretive = True
                # Track which terms were found
                if "matched_text" in result:
                    if not event.interpretive_terms_found:
                        event.interpretive_terms_found = []
                    event.interpretive_terms_found.append(result["matched_text"])

        # =====================================================================
        # Step 2: Named Actor Detection (V1 Rules 4 & 5) - based on text
        # =====================================================================

        if event.is_camera_friendly:
            words = text.split()
            first_word = words[0].lower() if words else ""

            # -----------------------------------------------------------------
            # Rule 4: Must have NAMED ACTOR anywhere in the text
            # V8.1: Check ANYWHERE, not just at start
            # V7.4: Also check event.actor_label (set by extraction pass)
            # -----------------------------------------------------------------

            has_named_actor = False

            # V7.4: Check if actor_label is already a named actor (from extraction)
            # This handles compound verbs like "twisted" inheriting actor from "grabbed"
            if event.actor_label:
                actor_lower = event.actor_label.lower()
                # Check if it's a Title + Name pattern
                if re.match(r'^(officer|sergeant|detective|captain|lieutenant|deputy|dr\.?|mr\.?|mrs\.?|ms\.?)\s+\w+', actor_lower):
                    has_named_actor = True
                # Or a proper name (two capitalized words)
                elif re.match(r'^[A-Z][a-z]+\s+[A-Z][a-z]+$', event.actor_label):
                    has_named_actor = True
                # Or Reporter
                elif actor_lower == 'reporter':
                    has_named_actor = True
                # Or a generic/descriptive actor ("The man", "The police", "The
                # officers"). Pattern 3 below recognises these as valid start-of-
                # sentence actors; the actor_label check must agree, or "The police
                # arrived" is quarantined as no_valid_actor while "The man arrived"
                # passes. See Check 4 in Step 2.5 for the same list.
                elif re.match(
                    r'^(the|a|an|this|that|another|one|two|three|four|five|more|several|some)?\s*'
                    r'(man|men|woman|women|person|people|police|officer|officers|sergeant|'
                    r'detective|witness|witnesses|neighbor|neighbour|neighbours|neighbors|guard|guards|'
                    r'driver|passenger|child|children|boy|boys|girl|girls|cyclist|pedestrian|'
                    r'bystander|bystanders|paramedic|paramedics|employee|manager|supervisor|'
                    r'customer|student|teacher|nurse|security|'
                    r'vehicle|car|cruiser|truck|van|bus|dog|animal|group|crowd|individual|individuals|'
                    r'thug|thugs|suspect|suspects|victim|victims)\b',
                    actor_lower,
                ):
                    has_named_actor = True
                # Or an indefinite person: "Someone told her", "Somebody behind
                # us threw a bottle", "One of them knocked over my table". These
                # name that an actor exists without naming who — exactly what a
                # camera-friendly report should say.
                elif re.match(
                    r'^(some|any|every)?\s*(one|body|thing|person|of them|of us)\b'
                    r'(\s+\w+){0,4}$',
                    actor_lower,
                ):
                    has_named_actor = True
                # Or a possessive + kin/role ("My father", "her son"), or an
                # inanimate subject of a state/change verb ("The apartment got
                # cold", "the heater broke"). Same lists as Check 4 below.
                elif re.match(
                    r"^(my|his|her|their|our|your|reporter's)\s+"
                    r'(father|mother|dad|mom|ma|son|daughter|boy|girl|'
                    r'brother|sister|husband|wife|partner|ex-husband|ex-wife|child|kids|grandfather|'
                    r'grandmother|grandson|granddaughter|uncle|aunt|boss|manager|driver|landlord|'
                    r'neighbour|neighbor|supervisor|coworker|colleague|roommate|friend)\b',
                    actor_lower,
                ) or re.match(
                    r'^(the|a|an|this|that|my|our|their)?\s*(apartment|house|room|heater|furnace|'
                    r'car|van|bus|truck|door|window|lock|wall|fence|hedge|table|phone|computer|'
                    r'clock|alarm|light|ceiling|floor|roof|pipe|wire|battery|key|letter|envelope|'
                    r'package|bag|box|camera|recording|video|audio)\b',
                    actor_lower,
                ):
                    has_named_actor = True

            # Pattern 1: Title + Name in TEXT (e.g., "Officer Jenkins")
            if not has_named_actor:
                title_pattern = r'\b(Officer|Sergeant|Detective|Captain|Lieutenant|Deputy|Dr\.?|Mr\.?|Mrs\.?|Ms\.?)\s+[A-Z][a-z]+'
                if re.search(title_pattern, text):
                    has_named_actor = True

            # Pattern 2: Two-word proper nouns (CASE SENSITIVE)
            # e.g., "Marcus Johnson", "Patricia Chen"
            if not has_named_actor:
                proper_noun_pattern = r'\b[A-Z][a-z]+\s+[A-Z][a-z]+\b'
                match = re.search(proper_noun_pattern, text)  # NO IGNORECASE
                if match:
                    # Verify it's not a common phrase like "He found", "My neighbor"
                    matched = match.group()
                    matched_first = matched.split()[0].lower()
                    skip_words = {'he', 'she', 'they', 'it', 'i', 'my', 'his', 'her', 'the', 'a', 'an', 'we', 'you'}
                    if matched_first not in skip_words:
                        has_named_actor = True

            # Pattern 3: Valid START patterns (entity classes, plurals)
            text_lower = text.lower()
            START_ACTOR_PATTERNS = [
                # Named persons at start
                r'^(officer|sergeant|detective|captain|lieutenant|deputy|dr\.?|mr\.?|mrs\.?|ms\.?)\s+\w+',
                # Entity classes at start (Another witness, The officers, This cruiser,
                # A girl was crying, Two boys were fighting)
                r'^(the|a|an|this|that|another|one|two|three|four|five|more|several|some)\s+(officer|officers|sergeant|detective|witness|witnesses|neighbor|neighbour|neighbours|neighbors|woman|women|man|men|person|people|vehicle|car|cruiser|guard|guards|driver|passenger|child|children|boy|boys|girl|girls|cyclist|pedestrian|bystander|bystanders|nurse|security|student|teacher|customer|employee|manager|supervisor)',
                # "The other guard", "The second officer": determiner + other/ordinal + role noun
                r'^(the|this|that)\s+(other|second|third|first|last|same)\s+(officer|officers|sergeant|detective|guard|guards|witness|witnesses|driver|passenger|child|children|boy|boys|girl|girls|nurse|security|student|teacher|customer|employee|manager|supervisor|man|woman|person|people)\b',
                # Generic plurals (Officers approached, Witnesses saw)
                r'^(officers|witnesses|bystanders|paramedics)\s+',
                # Indefinite persons (Someone told her, Somebody threw a bottle)
                r'^(some|any|every)?\s*(one|body|thing)\b',
                # Possessive + family/role noun (My father lives, her son broke,
                # his wife screamed): a kin term with a possessive names a
                # specific, reportable person.
                r'^(my|his|her|their|our|your)\s+(father|mother|dad|mom|ma|son|daughter|boy|girl|brother|sister|husband|wife|partner|ex-husband|ex-wife|son|child|kids|grandfather|grandmother|grandson|granddaughter|uncle|aunt|boss|manager|driver|landlord|neighbour|neighbor|supervisor|coworker|colleague|roommate|friend)',
            ]

            for pattern in START_ACTOR_PATTERNS:
                if re.match(pattern, text_lower):
                    has_named_actor = True
                    break

            # -----------------------------------------------------------------
            # Rule 5: Pronoun starts are OK ONLY if named actor exists elsewhere
            # "His partner, Officer Rodriguez" -> OK (Officer Rodriguez named)
            # "He found my wallet" -> NOT OK (who is He?)
            # -----------------------------------------------------------------

            PRONOUN_STARTS = {
                'he', 'she', 'they', 'it', 'we', 'i', 'you',
                'his', 'her', 'their', 'its', 'my', 'your', 'our',
                'him', 'them', 'us', 'me',
            }

            if first_word in PRONOUN_STARTS:
                if not has_named_actor:
                    event.is_camera_friendly = False
                    event.camera_friendly_confidence = 0.85
                    event.camera_friendly_reason = f"pronoun_start_no_named_actor:{first_word}"
                    event.actor_resolved = False
                else:
                    # Pronoun start with named actor elsewhere - OK but mark as needing resolution
                    event.actor_resolved = False
                    event.actor_resolution_method = "needs_context"
            elif not has_named_actor:
                # No valid actor pattern found at all
                event.is_camera_friendly = False
                event.camera_friendly_confidence = 0.80
                event.camera_friendly_reason = f"no_valid_actor:{first_word}"
                event.actor_resolved = False
            else:
                # Has named actor, mark as resolved
                event.actor_resolved = True
                event.actor_resolution_method = "direct"

        # =====================================================================
        # Step 2.5: Validate actor_label directly (V7 FIX)
        #
        # Even if text-based checks pass, verify actor_label is valid.
        # Filter out: bare roles, characterizations, fragments, None
        # =====================================================================

        if event.is_camera_friendly:
            actor = event.actor_label

            # List of bare roles that should NOT be camera-friendly. A role
            # with no actor determiner at all ("driver opened the door") says
            # nothing about who; "The driver", "A guard" and "The other
            # officer" are generic actors and pass Check 4 like any other.
            BARE_ROLES = {
                'partner', 'passenger', 'suspect', 'manager', 'driver',
                'victim', 'witness', 'officer', 'it', 'it all', 'they',
            }

            # Check 1: actor_label must exist
            if not actor:
                event.is_camera_friendly = False
                event.camera_friendly_confidence = 0.75
                event.camera_friendly_reason = "no_actor_label"

            # Check 2: actor_label must not be a bare role. The extractor's
            # noun_phrase() drops the determiner ("The driver" -> "driver"), so
            # a bare label is only bare when the event's own words carry no
            # determiner or possessive for it either.
            elif actor.lower().strip() in BARE_ROLES and not re.match(
                r'^(the|a|an|this|that|my|his|her|their|our|your|another|the other|'
                r'one|two|three|four|five|some|any|every|no|each|both)\s+' + re.escape(actor) + r'\b',
                text, re.IGNORECASE,
            ):
                event.is_camera_friendly = False
                event.camera_friendly_confidence = 0.75
                event.camera_friendly_reason = f"bare_role:{actor}"

            # Check 3: actor_label must not contain characterizations
            elif re.search(r'\b(brutal|psychotic|thug|violent|corrupt|evil|crazy)\b', actor, re.IGNORECASE):
                event.is_camera_friendly = False
                event.camera_friendly_confidence = 0.70
                event.camera_friendly_reason = f"characterization_in_actor:{actor[:30]}"

            # Check 4: actor_label should be a proper named entity
            # Must have either Title+Name pattern OR be a known entity: "Reporter",
            # or a named person p32 extracted ("Officer Smith" is labelled "Smith")
            # OR be a generic/descriptive actor that Step 2 already recognised as a
            # valid start-of-sentence actor ("The man", "The woman", "The police",
            # "The officers"). Quarantining those here contradicted Step 2 and the
            # fact-integrity tests ("The man attacked her." must stay an event), so
            # a determinate/generic actor label is accepted.
            elif actor != "Reporter":
                title_match = re.match(r'^(Officer|Sergeant|Detective|Captain|Lieutenant|Deputy|Dr\.?|Mr\.?|Mrs\.?|Ms\.?)\s+[A-Z][a-z]+', actor)
                proper_name = re.match(r'^[A-Z][a-z]+\s+[A-Z][a-z]+$', actor)  # Two-word proper noun
                # Generic/descriptive actor: a determiner (the/a/an/this/that) or a
                # plural/collective, followed by a common noun. "The man", "The
                # police", "The officers", "A guard". These name a kind of person,
                # not a specific one, which is exactly what a camera-friendly report
                # should say when the narrator does not name them.
                generic_actor = re.match(
                    r'^(the|a|an|this|that|another|one|two|three|four|five|more|several|some)?\s*'
                    r'(other|second|third|first|last|same)?\s*'
                    r'(man|men|woman|women|person|people|police|officer|officers|sergeant|'
                    r'detective|witness|witnesses|neighbor|neighbour|neighbours|neighbors|guard|guards|'
                    r'driver|passenger|child|children|boy|boys|girl|girls|cyclist|pedestrian|'
                    r'bystander|bystanders|paramedic|paramedics|employee|manager|supervisor|'
                    r'customer|student|teacher|nurse|security|'
                    r'vehicle|car|cruiser|truck|van|bus|dog|animal|group|crowd|man in|woman in|'
                    r'person in|individual|individuals|thug|thugs|suspect|suspects|victim|victims)+'
                    r'(\s+\w+){0,3}$',
                    actor, re.IGNORECASE,
                ) or re.match(
                    r'^(some|any|every)?\s*(one|body|thing|person|of them|of us)\b'
                    r'(\s+\w+){0,4}$',
                    actor, re.IGNORECASE,
                ) or re.match(
                    # Possessive + kin/role: "My father", "her son", "his wife".
                    r"^(my|his|her|their|our|your|reporter's)\s+"
                    r'(father|mother|dad|mom|ma|son|daughter|boy|girl|'
                    r'brother|sister|husband|wife|partner|ex-husband|ex-wife|child|kids|grandfather|'
                    r'grandmother|grandson|granddaughter|uncle|aunt|boss|manager|driver|landlord|'
                    r'neighbour|neighbor|supervisor|coworker|colleague|roommate|friend)\b',
                    actor, re.IGNORECASE,
                ) or re.match(
                    # Inanimate subjects of state/change verbs are reportable as
                    # themselves: "The apartment got cold", "the heater broke".
                    # The camera can show a cold apartment; quarantining the
                    # event would hide it.
                    r'^(the|a|an|this|that|my|our|their)?\s*(apartment|house|room|heater|furnace|'
                    r'car|van|bus|truck|door|window|lock|wall|fence|hedge|table|phone|computer|'
                    r'clock|alarm|light|ceiling|floor|roof|pipe|wire|battery|key|letter|envelope|'
                    r'package|bag|box|camera|recording|video|audio)\b',
                    actor, re.IGNORECASE,
                )
                if not title_match and not proper_name and actor not in listed_people and not generic_actor:
                    event.is_camera_friendly = False
                    event.camera_friendly_confidence = 0.70
                    event.camera_friendly_reason = f"invalid_actor_label:{actor[:30]}"

        # =====================================================================
        # Step 2.6: Factuality
        #
        # An actor+verb+target sentence cannot carry "did not" or "he said
        # that", so an event the narrator does not assert must never be
        # rebuilt as one: "I did not hit him" would become "Reporter hit him".
        # =====================================================================

        if event.factuality != "asserted":
            event.is_camera_friendly = False
            event.camera_friendly_confidence = 0.9
            event.camera_friendly_reason = f"not_asserted_{event.factuality}:{event.factuality_cue}"
            event.is_follow_up = False
            event.quality_score = 0.3
            disqualified_count += 1
            continue

        # =====================================================================
        # Step 2.7: Accusations
        #
        # "Smith lied" or "Smith robbed him" is a judgment, not something a camera
        # shows. The narrator's own admissions stay.
        # =====================================================================

        if event.action_verb in ACCUSATION_VERBS and event.actor_label != "Reporter":
            event.is_camera_friendly = False
            event.camera_friendly_confidence = 0.9
            event.camera_friendly_reason = f"accusation:{event.action_verb}"
            event.quality_score = 0.3
            disqualified_count += 1
            continue

        # =====================================================================
        # Step 3: Construct neutralized_description from resolved components
        #
        # This is the KEY step for camera-friendly events. We want:
        # - Actor resolved to name (not "I" or "he")
        # - Verb in past tense
        # - Target resolved or kept as object
        # - Interpretive language stripped
        # =====================================================================

        # Build neutralized description from components if we have a resolved actor
        if event.actor_label and event.action_verb:
            # V10: content-first construction. The old builder joined
            # actor + conjugated lemma + target, which silently dropped
            # complements, locations and second clauses: "Oscar Lund got out of
            # the van and yelled at me" became "Oscar Lund got.". Content is the
            # one thing a neutral report may never lose (the AI finishing gate's
            # own guard enforces the same rule), so the construction now starts
            # from the verbatim description and only rewrites the narrator's
            # pronouns to Reporter labels. Strip rules still run afterwards.
            constructed = _depronounalise(text, event.actor_label)

            # Ensure ends with period
            if constructed and not constructed.endswith('.'):
                constructed += '.'

            # Apply strip rules to remove remaining interpretive language
            neutralized = engine.apply_strip_rules(constructed)

            # Clean up any artifacts
            neutralized = re.sub(r'\s+\.', '.', neutralized)
            neutralized = re.sub(r'\s{2,}', ' ', neutralized)

            event.neutralized_description = neutralized.strip()
            event.neutralization_applied = True

        elif event.contains_interpretive and event.is_camera_friendly:
            # Fallback: If no resolved components, apply strip rules to original
            neutralized = engine.apply_strip_rules(text)
            if neutralized != text:
                event.neutralized_description = neutralized
                event.neutralization_applied = True

        # =====================================================================
        # Step 4: Update quality score based on classification
        # =====================================================================

        if event.is_camera_friendly:
            camera_friendly_count += 1
            # Base quality from confidence
            event.quality_score = event.camera_friendly_confidence

            # Penalize if neutralization was needed
            if event.neutralization_applied:
                event.quality_score = max(0.5, event.quality_score - 0.1)
        else:
            disqualified_count += 1
            event.quality_score = 0.3

    log.info(
        "classified_events",
        total=len(ctx.events),
        camera_friendly=camera_friendly_count,
        disqualified=disqualified_count,
    )

    ctx.add_trace(
        pass_name=PASS_NAME,
        action="classify_events",
        after=f"Classified {len(ctx.events)} events: {camera_friendly_count} camera-friendly, {disqualified_count} disqualified",
    )

    return ctx
