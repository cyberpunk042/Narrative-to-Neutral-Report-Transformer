"""
Pass 70 — Constrained Rendering

Renders the IR into neutral narrative text.

Supports two modes:
1. Template-based (default): Fast, deterministic, uses policy rules
2. LLM-based (optional): More fluent, uses constrained Flan-T5

Per LLM policy:
- Generator input is IR ONLY, never raw input text
- LLM proposes candidates, does not decide
- All outputs are validated before use
- Fallback to template if LLM fails validation
"""

from __future__ import annotations

import os
import re

from ntnrt.core.context import TransformContext
from ntnrt.core.logging import get_pass_logger
from ntnrt.ir.schema_v0_1 import WritingModel
from ntnrt.nlp.claims import fit_claim, fit_offence
from ntnrt.nlp.doubtful import find_doubts
from ntnrt.nlp.modifiers import Edit, Fit, fit_modifiers
from ntnrt.nlp.spacy_loader import get_nlp
from ntnrt.policy.engine import RuleMatch, get_policy_engine
from ntnrt.policy.models import RuleAction
from ntnrt.render.verbatim import mask_verbatim, unmask_verbatim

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


def _use_llm_render(ctx: TransformContext) -> bool:
    """The request decides; NTNRT_USE_LLM counts only if the request says nothing."""
    requested = ctx.request.metadata.get("rephrase")
    if requested is not None:
        return bool(requested)
    return os.environ.get("NTNRT_USE_LLM", "").lower() in ("1", "true", "yes")


def render(ctx: TransformContext) -> TransformContext:
    """
    Render IR to neutral text.

    Mode selection:
    - Request metadata ``rephrase`` (or NTNRT_USE_LLM=1) enables LLM rendering
    - Default is template-based rendering
    """
    if not ctx.segments:
        log.warning("empty_input", message="No segments to render")
        ctx.rendered_text = ""
        ctx.add_trace(
            pass_name=PASS_NAME,
            action="render_empty",
            after="No segments to render",
        )
        return ctx

    wanted = _use_llm_render(ctx)
    use_llm = wanted and _llm_available()
    if wanted and not use_llm:
        ctx.writing_models.append(WritingModel(
            step="rephrase", provider="local", outcome="not_available", on_this_computer=True,
        ))
    log.info("starting",
        mode="llm" if use_llm else "template",
        segments=len(ctx.segments),
    )

    if use_llm:
        return _render_llm(ctx)
    else:
        return _render_template(ctx)


def _llm_available() -> bool:
    """Check if LLM rendering is available."""
    try:
        from ntnrt.render.constrained import is_available
        return is_available()
    except ImportError:
        return False


def _render_llm(ctx: TransformContext) -> TransformContext:
    """Render using constrained LLM."""
    from ntnrt.render.constrained import ConstrainedLLMRenderer, rephrasing_model

    renderer = ConstrainedLLMRenderer()
    rendered_segments: list[str] = []
    rephrased = False

    for segment in ctx.segments:
        # Get related IR components
        segment_spans = [s for s in ctx.spans if s.segment_id == segment.id]
        segment_entities = [e for e in ctx.entities if any(
            m in [s.id for s in segment_spans] for m in e.mentions
        )]
        segment_events = [e for e in ctx.events if any(
            s in [sp.id for sp in segment_spans] for s in e.source_spans
        )]

        # First apply policy rules to get fallback
        engine = get_policy_engine(ctx.request.profile)
        fallback_text, _, _ = engine.apply_rules(segment.text, _fit_to_sentence)

        # Then render with LLM (falls back if validation fails)
        rendered = renderer.render(
            segment=segment,
            spans=segment_spans,
            entities=segment_entities,
            events=segment_events,
            fallback_text=fallback_text,
        )
        rephrased = rephrased or rendered != fallback_text

        rendered = _clean_text(rendered)
        if rendered.strip():
            rendered_segments.append(rendered)
            log.debug("llm_segment_rendered", segment_id=segment.id)

    ctx.rendered_text = " ".join(rendered_segments)

    ctx.writing_models.append(WritingModel(
        step="rephrase", provider="local", model=rephrasing_model(),
        outcome="applied" if rephrased else "no_change", on_this_computer=True,
    ))

    log.info("completed",
        mode="llm",
        segments_rendered=len(rendered_segments),
        output_chars=len(ctx.rendered_text),
    )

    ctx.add_trace(
        pass_name=PASS_NAME,
        action="rendered_llm",
        after=f"{len(rendered_segments)} segments via LLM",
    )

    return ctx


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
        cleaned_rendered = _clean_text(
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
                text=segment.text[d.start:d.end], kind=d.kind, start_offset=d.start, end_offset=d.end
            )
            for d in find_doubts(segment.text, edited)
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


def _is_finished(text: str) -> bool:
    return not text or text.rstrip("\"'”’)").endswith((".", "!", "?"))


def _clean_text(text: str, *, continues: bool = False, changed: bool = True) -> str:
    """
    Clean up artifacts from transformations.

    V5: Enhanced grammar fixes for common neutralization artifacts.
    A sentence that no rule changed stays as written, except for a missing period.
    """
    if not changed:
        result = text.strip()
        return result if continues or _is_finished(result) else result + "."

    result, quotes = mask_verbatim(text)

    # Remove double spaces
    while "  " in result:
        result = result.replace("  ", " ")

    # Remove orphaned punctuation
    result = result.replace(" .", ".").replace(" ,", ",")
    result = re.sub(r"(?<!\.)\.\.(?!\.)", ".", result).replace(",,", ",")  # not "..."

    # V5: Fix sentence start artifacts
    result = result.replace("He  ", "He ").replace("She  ", "She ")
    result = result.replace("They  ", "They ").replace("I  ", "I ")

    # V5: Fix common pronoun/article issues
    result = result.replace(" a a ", " a ")
    result = result.replace(" an an ", " an ")
    result = result.replace(" the the ", " the ")

    # V5: Fix dangling connectors
    result = result.replace(", and,", " and")
    result = result.replace(", but,", " but")
    result = result.replace(", or,", " or")

    # V5: Fix leading punctuation on sentences
    while result.startswith(", ") or result.startswith(". "):
        result = result[2:]

    # Trim
    result = unmask_verbatim(result, quotes).strip()

    # Ensure proper sentence ending (which may sit inside a closing quote)
    if not continues and not _is_finished(result):
        result += "."

    return result

