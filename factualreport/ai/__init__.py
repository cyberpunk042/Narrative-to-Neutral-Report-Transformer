"""
The optional steps in which a model writes. Both are off unless asked for.

They run after NTNRT: its report is complete without them, and it stays the report
whenever a model fails, is missing, or changes what the report says.
"""

from __future__ import annotations

import os

from factualreport.ai import rephrase as rephrasing
from factualreport.ai import review as reviewing
from factualreport.options import Options
from factualreport.result import WritingModel
from ntnrt.core.logging import get_pass_logger
from ntnrt.ir.enums import DiagnosticLevel
from ntnrt.ir.schema_v0_1 import Diagnostic, TraceEntry, TransformResult
from ntnrt.nlp.spacy_loader import remember_parses

log = get_pass_logger("ai")

_SHOWN = 3


def improve(result: TransformResult, options: Options) -> list[WritingModel]:
    """
    Let models improve the wording of `result`, as far as the options ask for it.

    Returns:
        The models that were asked, and what came of it
    """
    if result.status.value not in ("success", "partial"):
        return []
    used = []
    with remember_parses():
        if _wants_rephrasing(options):
            used.append(_rephrase(result))
            result.steps.append("rephrase")
        if options.ai_review != "off":
            if result.rendered_text:
                used.append(_review(result, options))
                result.steps.append("ai_review")
            else:
                _say(result, "info", "AI_REVIEW_SKIPPED", "No rendered report to finish")
    return used


def _wants_rephrasing(options: Options) -> bool:
    """The request decides; NTNRT_USE_LLM counts only if the request says nothing."""
    if options.rephrase is not None:
        return options.rephrase
    return os.environ.get("NTNRT_USE_LLM", "").lower() in ("1", "true", "yes")


def _rephrase(result: TransformResult) -> WritingModel:
    def note(outcome: str, model: str = "") -> WritingModel:
        return WritingModel(step="rephrase", provider="local", model=model, outcome=outcome, on_this_computer=True)

    if not rephrasing.is_available():
        return note("not_available")
    model = rephrasing.rephrasing_model()
    try:
        text, changed, refused = rephrasing.rephrase(result)
    except Exception as e:
        _say(result, "warning", "REPHRASE_ERROR",
             f"The wording could not be smoothed ({type(e).__name__}: {e}). The rules-only report is shown unchanged.")
        return note("error", model)
    if changed:
        _keep_draft(result, text, model)
    if changed or refused:
        _say(result, "info", "REPHRASE_APPLIED" if changed else "REPHRASE_REJECTED",
             f"{model} reworded {changed} sentence(s) of the narrative; "
             f"{len(refused)} more were not used because they changed the facts{_listed(refused)}")
    return note("applied" if changed else "rejected" if refused else "no_change", model)


def _review(result: TransformResult, options: Options) -> WritingModel:
    draft = result.rendered_text or ""
    notice = ""
    if options.clean_report:  # Its notice is ours to keep, not the model's
        notice, gap, rest = draft.partition("\n\n")
        notice, draft = notice + gap, rest
    review = reviewing.review_report(draft, provider=options.ai_review, model=options.ai_review_model)  # type: ignore[arg-type]

    def note(outcome: str) -> WritingModel:
        return WritingModel(
            step="ai_review", provider=review.provider, model=review.model,
            outcome=outcome, on_this_computer=reviewing.runs_here(review.provider),
        )

    if not review.enabled or review.verdict == "skipped":
        return note("not_available")

    if review.verdict == "error":
        _say(result, "warning", "AI_FINISH_ERROR",
             f"AI finishing ({review.provider}) could not complete: {review.error}. "
             "The rules-only report is shown unchanged.")
        log.warning("finish_error", provider=review.provider, error=review.error)
        return note("error")

    finished = reviewing.apply_completion(review, draft)
    if review.rejected:
        _say(result, "warning", "AI_FINISH_REJECTED",
             f"The version from {review.provider} was not used because it changed the facts"
             f"{_listed(review.rejected)}. The rules-only report is shown unchanged.")
        log.warning("finish_rejected", provider=review.provider, problems=len(review.rejected))
        return note("rejected")

    changed = finished != draft
    finisher = review.provider + (f" ({review.model})" if review.model else "")
    _say(result, "info", "AI_FINISH_APPLIED" if changed else "AI_FINISH_NO_CHANGE",
         f"Report finished by {finisher}; verdict: {review.verdict}; {len(review.findings)} rewrite(s) noted."
         + ("" if changed else " Completion matched the draft; draft kept."))
    if changed:
        notes = reviewing.format_findings(review)
        _keep_draft(result, notice + finished + (f"\n{notes}" if notes else ""), finisher)
    log.info("finish_complete", provider=review.provider, verdict=review.verdict, applied=changed)
    return note("applied" if changed else "no_change")


def _listed(problems: list[str]) -> str:
    if not problems:
        return ""
    more = f" (and {len(problems) - _SHOWN} more)" if len(problems) > _SHOWN else ""
    return ": " + "; ".join(problems[:_SHOWN]) + more


def _say(result: TransformResult, level: str, code: str, message: str) -> None:
    result.diagnostics.append(Diagnostic(
        id=f"diag_ai_{len(result.diagnostics) + 1:04d}", level=DiagnosticLevel(level),
        code=code, message=message, source="factualreport.ai",
    ))


def _keep_draft(result: TransformResult, text: str, model: str) -> None:
    """Show a model's version, and keep the one it replaces in the trace."""
    result.trace.append(TraceEntry(
        id=f"trace_ai_{len(result.trace) + 1:04d}", timestamp=result.timestamp, pass_name="factualreport.ai",
        action="draft_replaced", before=f"draft:\n{result.rendered_text}", after=f"finished by {model}",
    ))
    result.rendered_text = text
