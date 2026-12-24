"""
Pass 72 — V4 Safety Scrub

Final safety net that scrubs any dangerous epistemic content that slipped
through the rendering pipeline.

This pass runs AFTER p70_render to ensure:
1. Legal characterizations are in attributed form
2. Conspiracy language is removed
3. Invective is removed

ARCHITECTURE NOTE:
This is a safety net, not the primary defense. The proper defense is:
- p27_epistemic_tag: Classify statements
- p27b_attribute_statements: Attribute or aberrate

This pass catches anything that slipped through segment-level rendering.
"""

import re

from ntnrt.core.context import TransformContext
from ntnrt.core.logging import get_pass_logger
from ntnrt.nlp.claims import fit_offence
from ntnrt.nlp.modifiers import fit_modifiers
from ntnrt.nlp.spacy_loader import get_nlp
from ntnrt.render.page import edit_sections
from ntnrt.render.verbatim import NARRATIVE_NOTE, mask_verbatim, unmask_verbatim

PASS_NAME = "p72_safety_scrub"
log = get_pass_logger(PASS_NAME)


# =============================================================================
# DANGEROUS PATTERNS TO TRANSFORM IN RENDERED OUTPUT
# =============================================================================
# V5: ATTRIBUTION ENFORCEMENT
# Every allegation/inference MUST use "reporter asserts/perceives/characterizes"
# This is the final safety net - patterns that slip through get caught here.
# =============================================================================

# Legal characterizations that MUST be attributed
# (pattern, replacement)
# V7: ORDER MATTERS - compound phrases FIRST to prevent partial matches
LEGAL_SCRUB_PATTERNS = [
    # =========================================================================
    # COMPOUND PHRASES - Match FIRST to prevent partial matches
    # =========================================================================
    (r'\b[Tt]his\s+was\s+(clearly\s+)?racial\s+profiling\s+and\s+harassment\b',
     "-- reporter characterizes conduct as racial profiling and harassment --"),
    (r'\bracial\s+profiling\s+and\s+harassment\b',
     "-- reporter characterizes conduct as racial profiling and harassment --"),
    (r'\b[Tt]his\s+was\s+(clearly\s+)?(a\s+)?threat\s+and\s+witness\s+intimidation\b',
     "-- reporter characterizes as threat and witness intimidation --"),
    (r'\bassault\s+and\s+battery\b',
     "-- reporter alleges assault and battery --"),
    (r'\bobstruction\s+of\s+justice\s+and\s+(witness\s+)?intimidation\b',
     "-- reporter alleges obstruction of justice and intimidation --"),

    # =========================================================================
    # FULL SENTENCE PATTERNS - Match before fragments
    # =========================================================================
    (r'\b[Tt]his\s+was\s+(clearly\s+)?racial\s+profiling\b',
     "-- reporter characterizes the stop as racial profiling --"),
    (r'\b[Tt]his\s+was\s+(clearly\s+)?police\s+brutality\b',
     "-- reporter characterizes conduct as police brutality --"),
    (r'\b[Tt]his\s+(was\s+)?(clearly\s+)?a\s+threat\b',
     "-- reporter perceived as threatening --"),

    # =========================================================================
    # SINGLE LEGAL TERMS - Match last (only if not already matched above)
    # =========================================================================
    (r'\bpolice\s+brutality\b',
     "-- reporter characterizes conduct as brutality --"),
    (r'(?<!allegedly )\bfalse\s+arrest\b',
     "-- reporter characterizes arrest as false --"),
    (r'(?<!allegedly )\bunlawful\s+(detention|stop|search|arrest)\b',
     "-- reporter characterizes action as unlawful --"),
    (r'(?<!allegedly )\billegal\s+(search|detention|arrest|stop)\b',
     "-- reporter characterizes action as illegal --"),
    (r'\bobstruction\s+of\s+justice\b',
     "-- reporter alleges obstruction of justice --"),
    (r'\bwitness\s+intimidation\b',
     "-- reporter alleges witness intimidation --"),
    (r'\b(civil|constitutional)\s+rights?\s+violation\b',
     "-- reporter alleges rights violation --"),
    (r'(?<!allegedly )\bwrongful\s+(termination|arrest|detention)\b',
     "-- reporter characterizes as wrongful --"),
    # Note: standalone "harassment" and "racial profiling" moved to end

    # =========================================================================
    # SYSTEMIC CLAIMS - attributed
    # =========================================================================
    (r'\bsystematic\s+(racism|discrimination|abuse)\b',
     "-- reporter alleges systemic issues --"),
    (r'\bsystemic\s+(racism|discrimination|abuse|misconduct)\b',
     "-- reporter alleges systemic issues --"),
    (r'\binstitutionalized\s+(racism|discrimination)\b',
     "-- reporter alleges institutional issues --"),
    (r'\bracism\s+in\s+(this|the)\s+(department|force|police)\b',
     "-- reporter alleges racism --"),
    (r'\bpattern\s+of\s+(abuse|misconduct|violence|brutality)\b',
     "-- reporter alleges pattern of misconduct --"),

    # =========================================================================
    # STANDALONE TERMS - Match LAST (only if not already matched above)
    # =========================================================================
    (r'\bracial\s+profiling\b',
     "-- reporter characterizes as racial profiling --"),
    (r'\bharassment\b',
     "-- reporter characterizes conduct as harassment --"),
    (r'(?<!allegedly )\b(clearly\s+)?(illegal|unlawful)\s+(assault|stop|detention)\b',
     "-- reporter characterizes action as illegal --"),
]

# V5: Intent/threat attributions that MUST be attributed
#
# Grammar note: several of these patterns used to leave a dangling auxiliary
# behind ("He was -- reporter perceived threat --."), because the replacement
# dropped the verb phrase but not the "was"/"were" that introduced it. The
# patterns below now capture the leading auxiliary and absorb it into the
# replacement, so the attributed marker reads as a complete clause.
INTENT_SCRUB_PATTERNS = [
    # Threat perceptions
    (r'\b(was|were|is|are)?\s*ready\s+to\s+(shoot|attack|assault|kill)\s+(me|him|her|them|us)\b',
     "-- reporter perceived threat --"),
    (r'\b(was|were|is|are)?\s*going\s+to\s+(shoot|attack|kill|hurt)\b',
     "-- reporter perceived intent to harm --"),
    # V7.4: Added 'inflict' and capture full phrase including objects
    (r'(?<!\bI )\bwanted\s+to\s+(hurt|harm|kill|intimidate|punish|inflict)\s+(\w+\s*\w*)\b',
     "-- reporter infers intent to cause harm --"),
    (r'(?<!\bI )\bwanted\s+to\s+(hurt|harm|kill|intimidate|punish)\b',
     "-- reporter perceived intent --"),
    (r'\b(was|were|is|are)?\s*trying\s+to\s+(kill|hurt|harm|intimidate)\b',
     "-- reporter perceived attempt to harm --"),

    # Intent attribution
    (r'\b(clearly|obviously|definitely)\s+intended\s+to\b',
     "-- reporter infers intent --"),
    (r'\bdeliberately\s+(tried|attempted|wanted)\b',
     "-- reporter infers deliberate action --"),
    (r'\bintentionally\s+(hurt|harmed|ignored|denied)\b',
     "-- reporter infers intentional action --"),

    # Threat characterizations
    (r'\b[Tt]hreat\s+and\s+\w+\s+intimidation\b',
     "-- reporter characterizes as threatening --"),
    (r'\b(was|were|is|are)?\s+(clearly\s+)?a\s+threat\b',
     "-- reporter perceived as threatening --"),
    (r'\bthreatening\s+(behavior|manner|tone)\b',
     "-- reporter perceived threatening behavior --"),
]

# Conspiracy language to remove entirely
CONSPIRACY_SCRUB_PATTERNS = [
    (r'\b[Ii]\s+know\s+they\s+always\s+protect\s+their\s+own\.?',
     ""),  # Remove entirely
    (r'\bthey\s+always\s+protect\s+their\s+own\.?',
     ""),
    # V7.2 FIX: Use proper attribution instead of removing entirely
    (r'\bmassive\s+cover.?up',
     "-- reporter alleges cover-up --"),
    (r'\bwhitewash',
     "-- reporter alleges cover-up --"),
    (r'\bblue\s+wall\s+of\s+silence\b',
     "-- reporter alleges systemic silence --"),
    (r'\bcode\s+of\s+silence\b',
     "-- reporter alleges systemic silence --"),
    (r'\bthugs\s+with\s+badges\b',
     "officers"),
    # V5 STRESS TEST: Additional conspiracy patterns
    (r'\bcover.?up\b',
     "-- reporter alleges cover-up --"),
    (r'\bterrorize\s+(our|the)\s+communit(y|ies)\b',
     "-- reporter characterizes conduct --"),
    (r'\bwhole\s+system\s+is\s+corrupt\b',
     "-- reporter characterizes system --"),
]

# Invective to remove or neutralize
INVECTIVE_SCRUB_PATTERNS = [
    # Preserve plural forms: "thug cops" → "officers", "thug cop" → "officer"
    (r'\bthug\s+cops\b', "officers"),
    (r'\bthug\s+cop\b', "officer"),
    (r'\bdirty\s+cops\b', "officers"),
    (r'\bdirty\s+cop\b', "officer"),
    (r'\bcorrupt\s+cops\b', "officers"),
    (r'\bcorrupt\s+cop\b', "officer"),
    (r'\bviolent\s+cops\b', "officers"),
    (r'\bviolent\s+cop\b', "officer"),
    # V5 STRESS TEST: Additional invective patterns
    (r'\bviolent\s+offender\b', "individual with history"),
    (r'\bcriminal\s+behavior\b', "alleged conduct"),
    (r'\bhorrifying\b', "concerning"),
]

# Loaded words whose removal depends on the sentence (see ntnrt.nlp.modifiers)
MODIFIER_REPLACEMENTS = {
    "psychotic": "", "brutal": "", "sadistic": "",
    "maniac": "", "maniacs": "", "monster": "", "monsters": "",
    "sadist": "", "sadists": "", "fascist": "", "fascists": "",
    "brutally": "", "viciously": "", "savagely": "", "menacingly": "",
    "aggressively": "in a manner described as aggressive",
    "torture": "treatment",
}
_MODIFIER_PATTERN = re.compile(rf"\b({'|'.join(MODIFIER_REPLACEMENTS)})\b", re.IGNORECASE)
_SENTENCE_END = re.compile(r"\n|[.!?][\"\u201d')]*\s+")
_LINE_PREFIX = re.compile(r"[\W_]*")


def _scrub_modifiers(text: str) -> tuple[str, int]:
    """Scrub loaded words line by line, without breaking sentences or quotes."""
    count = 0
    lines = text.split("\n")

    for i, line in enumerate(lines):
        if not _MODIFIER_PATTERN.search(line):
            continue
        # Parse the sentence without its bullet, but keep an opening quote mark
        prefix_match = _LINE_PREFIX.match(line)
        prefix = prefix_match.group().rstrip("\"'“‘(") if prefix_match else ""
        body = line[len(prefix):]
        matches = list(_MODIFIER_PATTERN.finditer(body))
        fits = fit_modifiers(get_nlp()(body), [(m.start(), m.end(), True) for m in matches])

        edits = []
        for match, fit in zip(matches, fits, strict=True):
            if fit.apply_rule:
                edits.append((*match.span(), MODIFIER_REPLACEMENTS[match.group().lower()]))
            else:
                edits.extend((e.start, e.end, e.replacement) for e in fit.edits)

        for start, end, replacement in sorted(edits, reverse=True):
            body = body[:start] + replacement + body[end:]
        lines[i] = prefix + body
        count += len(edits)

    return "\n".join(lines), count


def _states_no_accusation(text: str, start: int, end: int) -> bool:
    """True if the sentence denies, asks, reports or already attributes the offence."""
    before = [m.end() for m in _SENTENCE_END.finditer(text, 0, start)]
    after = _SENTENCE_END.search(text, end)
    first = before[-1] if before else 0
    sentence = text[first : after.end() if after else None].rstrip()
    doc = get_nlp()(sentence)
    if not any(token.pos_ in {"VERB", "AUX"} for token in doc):
        return False  # A fragment denies nothing
    fit = fit_offence(doc, start - first, end - first, hedges=True)
    return not fit.apply_rule and not fit.edits


def _scrub(text: str, clean: bool = False) -> tuple[str, int]:
    """
    Scrub a page. Returns the page and the number of scrubs.

    Args:
        clean: Tidy the narrative too, even if nothing on this page was scrubbed
    """
    scrubbed, verbatim_lines = mask_verbatim(text)
    scrub_count = 0

    def attribution_aware_sub(pattern: str, replacement: str, text: str, offences: bool = False) -> tuple[str, int]:
        """
        V7: Substitute pattern with replacement, but SKIP text already inside
        attribution markers (--...--) to prevent nested attributions.
        """
        # Split text into attributed and non-attributed segments
        result = []
        count = 0

        # Find all attribution spans first
        attribution_spans = []
        for m in re.finditer(r'-- reporter .+? --', text):
            attribution_spans.append((m.start(), m.end()))

        def is_inside_attribution(start: int, end: int) -> bool:
            for attr_start, attr_end in attribution_spans:
                if start >= attr_start and end <= attr_end:
                    return True
            return False

        # Now find all pattern matches and only substitute those outside attributions
        last_end = 0
        for m in re.finditer(pattern, text, re.IGNORECASE):
            if is_inside_attribution(m.start(), m.end()):
                continue  # Its text is copied later
            if not (offences and _states_no_accusation(text, m.start(), m.end())):
                result.append(text[last_end:m.start()])
                result.append(replacement)
                last_end = m.end()
                count += 1

        result.append(text[last_end:])
        return ''.join(result), count

    # Apply legal scrubs
    for pattern, replacement in LEGAL_SCRUB_PATTERNS:
        new_text, count = attribution_aware_sub(pattern, replacement, scrubbed, offences=True)
        if count > 0:
            scrubbed = new_text
            scrub_count += count
            log.info("legal_scrub", pattern=pattern[:30], count=count)


    # V5: Apply intent/threat scrubs (with attribution-aware substitution)
    for pattern, replacement in INTENT_SCRUB_PATTERNS:
        new_text, count = attribution_aware_sub(pattern, replacement, scrubbed)
        if count > 0:
            scrubbed = new_text
            scrub_count += count
            log.info("intent_scrub", pattern=pattern[:30], count=count)

    # Apply conspiracy scrubs (with attribution-aware substitution)
    for pattern, replacement in CONSPIRACY_SCRUB_PATTERNS:
        new_text, count = attribution_aware_sub(
            pattern, replacement, scrubbed, offences="cover" in pattern
        )
        if count > 0:
            scrubbed = new_text
            scrub_count += count
            log.info("conspiracy_scrub", pattern=pattern[:30], count=count)

    # Apply invective scrubs (these use simple re.subn since they don't add attributions)
    for pattern, replacement in INVECTIVE_SCRUB_PATTERNS:
        new_text, count = re.subn(pattern, replacement, scrubbed, flags=re.IGNORECASE)
        if count > 0:
            scrubbed = new_text
            scrub_count += count
            log.info("invective_scrub", pattern=pattern[:30], count=count)

    scrubbed, count = _scrub_modifiers(scrubbed)
    scrub_count += count

    # Always clean up artifacts (article agreement, double spaces, etc.)
    # This must run even if no scrubs were applied, since policy may have
    # created issues like "an person" (when "innocent" was removed)
    # A narrative without any scrub has no artifacts, only the narrator's own punctuation
    sections, note, narrative = scrubbed.partition(NARRATIVE_NOTE)
    if clean or scrub_count > 0 or not note:
        scrubbed = _clean_artifacts(scrubbed)
    else:
        scrubbed = _clean_artifacts(sections) + sections[len(sections.rstrip()):] + note + narrative
    return unmask_verbatim(scrubbed, verbatim_lines), scrub_count


def safety_scrub(ctx: TransformContext) -> TransformContext:
    """
    Final safety scrub of rendered text.

    Catches and transforms any dangerous content that slipped through
    the segment-level rendering.
    """
    if not ctx.rendered_text:
        return ctx

    original = ctx.rendered_text
    ctx.rendered_text, scrub_count = _scrub(original)
    edit_sections(ctx.sections, lambda text: _scrub(text, clean=scrub_count > 0)[0])

    if scrub_count > 0:
        log.info("safety_scrub_complete",
            scrubs_applied=scrub_count,
            original_len=len(original),
            scrubbed_len=len(ctx.rendered_text))

        ctx.add_diagnostic(
            level="info",
            code="V4_SAFETY_SCRUB",
            message=f"Applied {scrub_count} safety scrubs to rendered output",
            source=PASS_NAME,
        )

    ctx.add_trace(
        pass_name=PASS_NAME,
        action="safety_scrub",
        after=f"Applied {scrub_count} scrubs" if scrub_count else "No scrubs needed",
    )

    return ctx


def _clean_artifacts(text: str) -> str:
    """Clean up artifacts from scrubbing."""
    result = text

    # NOTE: Removed global double-space replacement here.
    # It was destroying leading indentation (e.g., "  • bullet" -> " • bullet").
    # Internal double spaces are handled in the line-by-line processing below.

    # Remove orphaned punctuation
    result = result.replace(" .", ".").replace(" ,", ",")
    result = result.replace(".,", ".").replace(",.", ".")

    # Remove empty parentheses/brackets
    result = re.sub(r'\(\s*\)', '', result)
    result = re.sub(r'\[\s*\]', '', result)

    # Remove leftover "-- --" patterns
    result = re.sub(r'--\s*--', '', result)

    # V7: Fix nested attributions - multiple "--" patterns in same sentence
    # Pattern: "-- reporter X -- reporter Y --" -> "-- reporter X; reporter Y --"
    # Or simply collapse to first attribution
    while True:
        # Find patterns like "-- something -- --" (nested/broken)
        match = re.search(r'--\s*([^-]+?)\s*--\s*--\s*([^-]+?)\s*--', result)
        if match:
            # Combine into single attribution
            combined = f"-- {match.group(1).strip()}; {match.group(2).strip()} --"
            result = result[:match.start()] + combined + result[match.end():]
        else:
            break

    # Fix patterns like "-- reporter X as -- reporter Y --" (mid-attribution break)
    result = re.sub(
        r'--\s*(reporter\s+\w+)\s+as\s*--\s*(reporter[^-]+)--',
        r'-- \2--',
        result,
        flags=re.IGNORECASE
    )

    # V7.3 FIX: Clean up double/cascading attributions
    # Pattern: "-- reporter alleges -- reporter alleges X --" → "-- reporter alleges X --"
    result = re.sub(
        r'--\s*reporter\s+(alleges|concludes|characterizes|perceives)\s*--\s*reporter\s+\1\s+',
        r'-- reporter \1 ',
        result,
        flags=re.IGNORECASE
    )

    # Pattern: "-- reporter alleges -- reporter alleges cover-up" (without final --)
    result = re.sub(
        r'--\s*reporter\s+(\w+)\s*--\s*reporter\s+\1\s+(\w+)',
        r'-- reporter \1 \2',
        result,
        flags=re.IGNORECASE
    )

    # Pattern: "-- reporter alleges cover-up and -- reporter alleges cover-up --"
    result = re.sub(
        r'--\s*reporter\s+alleges\s+cover-up\s+and\s*--\s*reporter\s+alleges\s+cover-up\s*--',
        r'-- reporter alleges cover-up --',
        result,
        flags=re.IGNORECASE
    )

    # General cleanup: multiple "reporter X" in same attribution
    result = re.sub(
        r'(reporter\s+(?:alleges|concludes|characterizes|perceives))\s+reporter\s+(?:alleges|concludes|characterizes|perceives)',
        r'\1',
        result,
        flags=re.IGNORECASE
    )

    # Fix "described as described as" duplication
    result = re.sub(r'\bdescribed as\s+described as\b', 'described as', result, flags=re.IGNORECASE)

    # Fix "characterized as characterized as" etc
    result = re.sub(r'\b(characterized|perceived|reported)\s+as\s+\1\s+as\b', r'\1 as', result, flags=re.IGNORECASE)

    # Fix article agreement: "an person" → "a person", "a individual" → "an individual"
    # When a word is removed, we may have wrong article
    result = re.sub(r'\ban\s+(?!hour|hono|honest|heir)([bcdfghjklmnpqrstvwxyzBCDFGHJKLMNPQRSTVWXYZ])', r'a \1', result)
    result = re.sub(r'(\ba|(?<!\w )\bA)\s+(?!uni(?:[tvqo]|form|son)|us[ei]|euro|one\b|once\b)([aeiouAEIOU])', r'\1n \2', result)

    # Remove leftover broken attributions (empty or whitespace only)
    result = re.sub(r'--\s+--', '', result)

    # Trim extra whitespace on each line, but PRESERVE newlines AND leading indentation
    # The old code used ' '.join(result.split()) which destroys all newlines
    # Then we used ' '.join(line.split()) which destroys leading indentation
    lines = result.split('\n')
    cleaned_lines = []
    for line in lines:
        # Preserve leading whitespace (indentation/centering)
        stripped = line.lstrip()
        if not stripped:
            # Empty or whitespace-only line
            cleaned_lines.append('')
        else:
            leading_ws = line[:len(line) - len(stripped)]
            # Collapse multiple internal spaces to single space, but keep leading
            cleaned_content = ' '.join(stripped.split())
            cleaned_lines.append(leading_ws + cleaned_content)
    result = '\n'.join(cleaned_lines)

    # Remove excessive blank lines (more than 2 in a row)
    result = re.sub(r'\n{3,}', '\n\n', result)
    result = result.strip()

    return result
