"""What the Engine refuses before anything is analyzed, and why."""

from __future__ import annotations

from ntnrt.core.context import TransformContext, TransformRequest
from ntnrt.ir.enums import DiagnosticLevel, TransformStatus
from ntnrt.ir.schema_v0_1 import Diagnostic, TransformResult
from ntnrt.nlp.language import blank, can_read, find_foreign, guess

MAX_CHARACTERS = 100_000


def why_not(text: str, max_characters: int) -> tuple[str, str] | None:
    """Code and message if no report can be made of ``text``."""
    if not text.strip():
        return "EMPTY_INPUT", "There is no text to make a report of."
    if len(text) > max_characters:
        return "INPUT_TOO_LONG", (
            f"The text has {len(text):,} characters; the limit is {max_characters:,}. Split it, or raise the limit."
        )
    if language := can_read(text):
        return "LANGUAGE_NOT_SUPPORTED", (
            f"Only English can be read, and this text looks like {language.name}. "
            "No report was made, because it would be wrong."
        )
    return None


def refusal(code: str, message: str) -> TransformResult:
    """A result without a report. It holds nothing of the text."""
    ctx = TransformContext.from_request(TransformRequest(text=""))
    ctx.status = TransformStatus.REFUSED
    ctx.add_diagnostic(level="error", code=code, message=message, source="engine")
    return ctx.to_result()


def warn_if_unclear(text: str, result: TransformResult) -> None:
    """Say so if the language of a report's text could not be determined."""
    if not guess(blank(text, find_foreign(text))).english:
        result.diagnostics.append(Diagnostic(
            id="language", level=DiagnosticLevel.WARNING, code="LANGUAGE_UNCLEAR", source="engine",
            message="It is not clear that this text is English. In another language the report would be wrong.",
        ))
