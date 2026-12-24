"""
Pass 76 — LLM Review Gate (optional AI validation, before the report is shown)

Runs AFTER rendering/packaging, on the generated report only. The model
validates wording and may propose a neutral completion; it never decides.
Findings are appended as a clearly-marked suggestions block and are never
merged into rendered_text automatically.

Off unless asked for:
- request metadata: TransformRequest(metadata={"ai_review": True|provider})
- CLI: --ai-review / --ai-review-provider / --ai-review-model
- env: NTNRT_AI_REVIEW_AUTO=1, NTNRT_LLM_REVIEW_PROVIDER

Never raises: any provider failure becomes a diagnostic, report untouched.
"""

from __future__ import annotations

from ntnrt.core.context import TransformContext
from ntnrt.core.logging import get_pass_logger
from ntnrt.validation.llm_review import (
    ProviderName,
    ReviewResult,
    format_findings,
    review_report,
)

PASS_NAME = "p76_llm_review"
log = get_pass_logger(PASS_NAME)


def llm_review(ctx: TransformContext) -> TransformContext:
    """Validate the generated report with an optional AI reviewer."""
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
            message="No rendered report to review",
            source=PASS_NAME,
        )
        return ctx

    result: ReviewResult = review_report(ctx.rendered_text, provider=provider_arg, model=model)

    ctx.add_trace(
        pass_name=PASS_NAME,
        action="llm_review",
        before=f"provider={result.provider}",
        after=f"verdict={result.verdict}, findings={len(result.findings)}",
    )

    if not result.enabled or result.verdict == "skipped":
        return ctx

    if result.verdict == "error":
        ctx.add_diagnostic(
            level="warning",
            code="AI_REVIEW_ERROR",
            message=f"AI review ({result.provider}) could not complete: {result.error}. "
            "The deterministic report is unchanged.",
            source=PASS_NAME,
        )
        log.warning("review_error", provider=result.provider, error=result.error)
        return ctx

    suggestions = format_findings(result)
    if suggestions:
        # Suggestions are appended to the output, never merged into the report
        ctx.rendered_text = f"{ctx.rendered_text}\n{suggestions}"

    ctx.add_diagnostic(
        level="info",
        code="AI_REVIEW_COMPLETE",
        message=(
            f"AI review ({result.provider}"
            + (f", {result.model}" if result.model else "")
            + f") verdict: {result.verdict}; {len(result.findings)} rewrite(s)"
            + ("; proposed completion included" if result.proposed_completion else "")
            + ". Nothing is applied automatically."
        ),
        source=PASS_NAME,
    )
    log.info(
        "review_complete",
        provider=result.provider,
        model=result.model,
        verdict=result.verdict,
        findings=len(result.findings),
        has_completion=bool(result.proposed_completion),
    )
    return ctx
