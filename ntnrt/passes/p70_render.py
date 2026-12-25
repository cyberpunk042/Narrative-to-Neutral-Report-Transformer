"""
Pass 70 — Rendering

Renders the IR into neutral narrative text with the policy rules. No model writes
here: rewording by a model is an optional step of the Engine (factualreport/ai).
"""

from __future__ import annotations

import re
from bisect import bisect_right
from dataclasses import replace

from ntnrt.core.context import TransformContext
from ntnrt.core.logging import get_pass_logger
from ntnrt.nlp.accusation_table import Passage, find_passages
from ntnrt.nlp.claims import fit_claim, fit_offence
from ntnrt.nlp.doubtful import find_doubts
from ntnrt.nlp.modifiers import Edit, Fit, fit_modifiers
from ntnrt.nlp.spacy_loader import get_nlp
from ntnrt.passes.other_language import put_back
from ntnrt.policy.engine import RuleMatch, get_policy_engine
from ntnrt.policy.models import RuleAction
from ntnrt.render.neutral import clean_text

PASS_NAME = "p70_render"
log = get_pass_logger(PASS_NAME)


def _fit_to_sentence(text: str, matches: list[RuleMatch]) -> list[Fit]:
    doc = get_nlp()(text)
    modifiers = [m for m in matches if not (m.rule.claim or m.rule.offence)]
    spans = [(m.start, m.end, m.rule.action is not RuleAction.REFRAME) for m in modifiers]
    modifier_fits = iter(fit_modifiers(doc, spans))
    offences = [(m.start, m.end) for m in matches if m.rule.offence]
    fits = []
    for m in matches:
        reframes = m.rule.action is RuleAction.REFRAME
        if m.rule.offence:
            fits.append(fit_offence(doc, m.start, m.end, hedges=reframes, others=offences))
        elif m.rule.claim:
            fits.append(fit_claim(doc, m.start, m.end, hedges=reframes))
        else:
            fits.append(next(modifier_fits))
    return _without_loose_and(text, matches, fits)


def _without_loose_and(text: str, matches: list[RuleMatch], fits: list[Fit]) -> list[Fit]:
    """"illegally and intentionally reporting" -> "reporting", not "and reporting"."""
    removed = [
        i for i, (m, fit) in enumerate(zip(matches, fits, strict=True))
        if fit.apply_rule and m.rule.action in {RuleAction.REMOVE, RuleAction.STRIP}
    ]
    for i in removed:
        for j in removed:
            between = text[matches[i].end:matches[j].start]
            if matches[i].end < matches[j].start and between.strip().lower() in {"and", "or", "&"}:
                fits[i] = Fit(edits=[Edit(matches[i].start, matches[j].start, "")])
        # "illegally and inaccurately" with the second word kept
        after = re.match(r"\s+(?:and|or|&)\s+(?=\w+ly\b)", text[matches[i].end :], re.IGNORECASE)
        if after and fits[i].apply_rule:
            fits[i] = Fit(edits=[Edit(matches[i].start, matches[i].end + after.end(), "")])
        # "illegally and intentionally" with the first word kept
        before = re.search(r"\w+ly(\s+(?:and|or|&)\s+)$", text[: matches[i].start], re.IGNORECASE)
        if before and not any(matches[j].end == before.start(1) for j in removed):
            fits[i] = Fit(edits=[Edit(before.start(1), matches[i].end, "")])
    return fits


def render(ctx: TransformContext) -> TransformContext:
    """
    Render IR to neutral text, with the policy rules.
    """
    put_back(ctx)
    if not ctx.segments:
        log.warning("empty_input", message="No segments to render")
        ctx.rendered_text = ""
        ctx.add_trace(
            pass_name=PASS_NAME,
            action="render_empty",
            after="No segments to render",
        )
        return ctx

    return _render_template(ctx)


def _render_template(ctx: TransformContext) -> TransformContext:
    """
    Render using template-based policy rules.

    ARCHITECTURE NOTE (Post-Refactor):
    - Policy rules are the SINGLE source of transformation decisions
    - Context annotations (from p25_annotate_context) inform rule conditions
    - This pass ONLY applies policy decisions, no independent logic
    - neutral_text and applied_rules stored on each segment for traceability
    - transforms[] records individual changes for diff visualization
    """
    from ntnrt.ir.schema_v0_1 import SegmentDoubt, SegmentTransform

    engine = get_policy_engine(ctx.request.profile)

    rendered_segments: list[str] = []
    total_transforms = 0

    pointed_out = _pointed_out([segment.text for segment in ctx.segments])

    for index, segment in enumerate(ctx.segments):
        # Apply policy rules WITH segment context
        # The policy engine will:
        # 1. Find matching rules
        # 2. Check rule conditions against segment.contexts
        # 3. Apply only rules whose conditions are met
        # 4. Return detailed transform records for diff visualization
        rendered, decisions, transform_details = engine.apply_rules_with_context(
            segment.text, segment.contexts, _fit_to_sentence
        )
        total_transforms += len(decisions)

        # Store per-segment neutral text for traceability
        cleaned_rendered = clean_text(
            rendered, continues=_continues(ctx, index), changed=bool(transform_details)
        )
        if cleaned_rendered[:1].islower() and (
            segment.text[:1].isupper() or _starts_sentence(ctx, index)
        ):
            cleaned_rendered = cleaned_rendered[0].upper() + cleaned_rendered[1:]
        if cleaned_rendered != segment.text:
            segment.neutral_text = cleaned_rendered

        # Store applied rule IDs for traceability
        segment.applied_rules = [d.rule_id for d in decisions]

        # NEW: Store transform details for diff visualization
        for td in transform_details:
            segment.transforms.append(SegmentTransform(
                original_text=td.original_text,
                replacement_text=td.replacement_text,
                start_offset=td.start_offset,
                end_offset=td.end_offset,
                reason_code=td.reason_code,
                reason_message=td.reason_message,
                policy_rule_id=td.rule_id,
                keep_original=td.keep_original,
            ))

        edited = [(td.start_offset, td.end_offset) for td in transform_details]
        segment.doubts = [
            SegmentDoubt(
                text=segment.text[d.start:d.end], kind=d.kind, start_offset=d.start, end_offset=d.end,
                because=list(d.because),
            )
            for d in find_doubts(segment.text, edited, pointed_out[index])
        ]

        # Add to combined output
        if cleaned_rendered.strip():
            rendered_segments.append(cleaned_rendered)
            log.debug("segment_rendered",
                segment_id=segment.id,
                transforms=len(decisions),
            )

    ctx.rendered_text = " ".join(rendered_segments)

    log.info("completed",
        mode="template",
        segments_rendered=len(rendered_segments),
        total_transforms=total_transforms,
        output_chars=len(ctx.rendered_text),
    )

    ctx.add_trace(
        pass_name=PASS_NAME,
        action="rendered_template",
        after=f"{len(rendered_segments)} segments, {total_transforms} policy transforms",
    )

    return ctx


def _pointed_out(sentences: list[str]) -> list[list[Passage]]:
    """What the table of weights finds in each sentence. It reads them together: neighbours count."""
    found: list[list[Passage]] = [[] for _ in sentences]
    starts = [0]
    for sentence in sentences:
        starts.append(starts[-1] + len(sentence) + 1)
    for passage in find_passages(" ".join(sentences)):
        index = bisect_right(starts, passage.start) - 1
        end = min(passage.end - starts[index], len(sentences[index]))
        found[index].append(replace(passage, start=passage.start - starts[index], end=end))
    return found


def _continues(ctx: TransformContext, index: int) -> bool:
    """
    True if the narrator's sentence goes on in the next segment.

    The parser sometimes splits one sentence in two. A period there would make
    "I braked but I could not stop" into "I braked. But I could not stop".
    """
    if index + 1 >= len(ctx.segments):
        return False
    segment, following = ctx.segments[index], ctx.segments[index + 1]
    if segment.text.rstrip().rstrip("\"'”’").endswith((".", "!", "?")):
        return False
    source = ctx.normalized_text or ctx.raw_text
    return "\n" not in source[segment.end_char:following.start_char]


_ABBREVIATIONS = ("rep.", "dept.", "acct.", "approx.", "etc.", "vs.", "inc.", "corp.", "co.", "st.",
                  "ave.", "mr.", "mrs.", "ms.", "dr.", "no.", "e.g.", "i.e.", "ext.", "...", "..")


def _starts_sentence(ctx: TransformContext, index: int) -> bool:
    """False after "the rep.", after a quote ('"Stop!" he said') and without a period before it."""
    if index == 0:
        return True
    before = ctx.segments[index - 1].text.rstrip().lower()
    return before.endswith((".", "!", "?")) and before.split()[-1] not in _ABBREVIATIONS
