"""What the caller gets back."""

from __future__ import annotations

from dataclasses import dataclass, field
from functools import cached_property
from typing import Any

from factualreport.record import Record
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
    """

    result: TransformResult
    source: str
    record: Record
    metadata: dict[str, Any] = field(default_factory=dict)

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
        """The report as structured data."""
        return build_structured_output(self.result, self.source)
