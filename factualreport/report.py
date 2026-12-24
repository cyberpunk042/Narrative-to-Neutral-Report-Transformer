"""What the caller gets back."""

from __future__ import annotations

from dataclasses import dataclass, field
from functools import cached_property
from typing import Any

from factualreport.details import Details
from factualreport.record import Record
from factualreport.result import Result
from ntnrt.ir.schema_v0_1 import Diagnostic, TransformResult
from ntnrt.output.structured import StructuredOutput, build_structured_output


@dataclass(frozen=True)
class Report:
    """
    One neutral report.

    Attributes:
        result: NTNRT's full result.
        source: The narrative as processed. For a clean report, without the identifiers.
        record: How the report was made: versions, rules, options and models.
        metadata: Exactly what the caller sent. It never affects the report.
        details: With ``Options(details="separate")``: who and what the labels stand for.
            Never part of `text`, `data` or `to_json`. Save it apart, with `details.to_json()`.
    """

    result: TransformResult
    source: str
    record: Record
    metadata: dict[str, Any] = field(default_factory=dict)
    details: Details | None = field(default=None, repr=False)

    @property
    def status(self) -> str:
        """``success``, ``partial``, ``refused`` or ``error``."""
        return self.result.status.value

    @property
    def text(self) -> str:
        """The report. Empty if none was made; ``diagnostics`` says why."""
        return self.result.rendered_text or ""

    @property
    def diagnostics(self) -> list[Diagnostic]:
        """What a reader should check."""
        return self.result.diagnostics

    @cached_property
    def content(self) -> StructuredOutput:
        """
        NTNRT's working data, for the web page and for debugging.

        It can change at any time and is not always neutral. Programs should use `to_json`.
        """
        return build_structured_output(self.result, self.source)

    @cached_property
    def data(self) -> Result:
        """The report as data, in the published format. See factualreport/result.py."""
        return Result.from_report(self)

    def to_json(self, indent: int | None = 2) -> str:
        """The report as JSON, following the schema in factualreport/schema."""
        return self.data.model_dump_json(indent=indent)
