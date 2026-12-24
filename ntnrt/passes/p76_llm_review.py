"""
Pass 76 — LLM Finishing Gate (AI completes what the rules could not)

Runs AFTER rendering/packaging, on the generated draft. The model finishes
the neutralization the automated rules left incomplete or failed at, and
its completion BECOMES the report shown to the user — the production
version, not a second draft.

Provenance is kept: the rules' draft is preserved in the trace and a
diagnostic names the model that finished the report. If the review fails
or returns nothing usable, the rules-only draft is shown unchanged.

Off unless asked for:
- request metadata: TransformRequest(metadata={"ai_review": True|provider})
- CLI: --ai-review / --ai-review-provider / --ai-review-model
- env: NTNRT_AI_REVIEW_AUTO=1, NTNRT_LLM_REVIEW_PROVIDER

Never raises: any provider failure falls back to the draft untouched.
"""

from __future__ import annotations

from ntnrt.core.context import TransformContext
from ntnrt.core.logging import get_pass_logger
from ntnrt.ir.schema_v0_1 import WritingModel
from ntnrt.validation.llm_review import (
    ProviderName,
    ReviewResult,
    apply_completion,
    format_findings,
    review_report,
    runs_here,
)

PASS_NAME = "p76_llm_review"
log = get_pass_logger(PASS_NAME)


def llm_review(ctx: TransformContext) -> TransformContext:
    """Finish the neutralization with an optional AI reviewer."""
    metadata = ctx.request.metadata or {}
    requested = metadata.get("ai_review")
    if not requested:
        return ctx  # The choice is off unless asked for

    raw_provider = requested if isinstance(requested, str) and requested != "true" else None
    provider_arg: ProviderName | None = raw_provider  # type: ignore[assignment]
    model = metadata.get("ai_review_model") if isinstance(metadata.get("ai_review_model"), str) else None

    if not ctx.rendered_text:
        ctx.add_diagnostic(
            level="info",
            code="AI_REVIEW_SKIPPED",
            message="No rendered report to finish",
            source=PASS_NAME,
        )
        return ctx

    draft = ctx.rendered_text
    result: ReviewResult = review_report(draft, provider=provider_arg, model=model)

    ctx.add_trace(
        pass_name=PASS_NAME,
        action="llm_finish",
        before=f"provider={result.provider}, draft_chars={len(draft)}",
        after=f"verdict={result.verdict}, completion_chars={len(result.proposed_completion)}",
    )

    def note(outcome: str) -> None:
        ctx.writing_models.append(WritingModel(
            step="ai_review", provider=result.provider, model=result.model,
            outcome=outcome, on_this_computer=runs_here(result.provider),
        ))

    if not result.enabled or result.verdict == "skipped":
        note("not_available")
        return ctx

    if result.verdict == "error":
        # Fallback: the rules' draft is the report, unchanged
        note("error")
        ctx.add_diagnostic(
            level="warning",
            code="AI_FINISH_ERROR",
            message=(
                f"AI finishing ({result.provider}) could not complete: {result.error}. "
                "The rules-only report is shown unchanged."
            ),
            source=PASS_NAME,
        )
        log.warning("finish_error", provider=result.provider, error=result.error)
        return ctx

    finished = apply_completion(result, draft)
    if result.rejected:
        note("rejected")
        shown = "; ".join(result.rejected[:3])
        more = f" (and {len(result.rejected) - 3} more)" if len(result.rejected) > 3 else ""
        ctx.add_diagnostic(
            level="warning",
            code="AI_FINISH_REJECTED",
            message=(
                f"The version from {result.provider} was not used because it changed the facts: {shown}{more}. "
                "The rules-only report is shown unchanged."
            ),
            source=PASS_NAME,
        )
        log.warning("finish_rejected", provider=result.provider, problems=len(result.rejected))
        return ctx
    changed = finished != draft
    note("applied" if changed else "no_change")
    ctx.rendered_text = finished

    # Provenance: what finished the report, and where the draft went
    finisher = f"{result.provider}" + (f" ({result.model})" if result.model else "")
    ctx.add_diagnostic(
        level="info",
        code="AI_FINISH_APPLIED" if changed else "AI_FINISH_NO_CHANGE",
        message=(
            f"Report finished by {finisher}; verdict: {result.verdict}; "
            f"{len(result.findings)} rewrite(s) noted."
            + ("" if changed else " Completion matched the draft; draft kept.")
        ),
        source=PASS_NAME,
    )
    if changed:
        ctx.add_trace(
            pass_name=PASS_NAME,
            action="draft_replaced",
            before=f"draft:\n{draft}",
            after=f"finished by {finisher}",
        )
        notes = format_findings(result)
        if notes:
            ctx.rendered_text = f"{finished}\n{notes}"

    log.info(
        "finish_complete",
        provider=result.provider,
        model=result.model,
        verdict=result.verdict,
        findings=len(result.findings),
        applied=changed,
    )
    return ctx
