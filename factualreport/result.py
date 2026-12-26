"""
The result format: what other programs may rely on.

These classes are the promise. They are written out here, apart from NTNRT's own
data, so that a change inside NTNRT cannot change the format unnoticed.

Rules for a change:

- A new optional field, section or code raises the minor number (1.0 -> 1.1).
- Removing or renaming something, or changing its type or meaning, raises the
  major number (1.0 -> 2.0).
- Readers ignore fields and sections they do not know.

After a change, write the schema file with ``python scripts/write_result_schema.py``.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING, Any

from pydantic import BaseModel, Field, SerializerFunctionWrapHandler, model_serializer

from factualreport.changes import find_changes
from ntnrt.render.page import SECTIONS

if TYPE_CHECKING:
    from factualreport.report import Report

FORMAT_VERSION = "1.6"
SCHEMA_FILE = Path(__file__).parent / "schema" / f"result-{FORMAT_VERSION}.json"


class Item(BaseModel):
    """
    One item of a section. Only `text` is always there.

    What `group` and `note` hold is described with each section, under `x-sections`.
    """

    text: str = Field(description="In full, also where the report shortens it")
    group: str | None = Field(None, description="Code for the kind of item within the section")
    note: str | None = Field(None, description="Remark for a person")
    speaker: str | None = Field(None, description="Quotes: who said it, as named in the narrative")
    when: str | None = Field(None, description="Timeline: the narrator's words for the time")
    replacement: str | None = Field(None, description="Original wording: the neutral words used instead")
    sentence: str | None = Field(None, description="The narrator's whole sentence, verbatim")
    certainty: str | None = Field(None, description=(
        "How the narrator puts it: uncertain, believed, reported, possible, "
        "intended (wanted, tried or unable to), denied, asked or unclear. "
        "It names the wording, not how likely it is. Missing means that no reservation was recognized, "
        "NOT that the narrator is certain. Later versions can add values"
    ))
    said_in: list[int] | None = Field(None, description=(
        "Where the narrator says it: numbers of `sentences` of the result, counted from 1. For a person: where they are "
        "named, not every \"he\". Missing for the Reporter, for the narrative, and in results from before format 1.6"
    ))

    @model_serializer(mode="wrap")
    def _without_empty_fields(self, write: SerializerFunctionWrapHandler) -> dict[str, Any]:
        return {name: value for name, value in write(self).items() if value is not None}


class Section(BaseModel):
    """One section of the report."""

    id: str = Field(description="One of the ids listed under `x-sections`. Later versions can add more")
    title: str = Field(description="As printed. Can change at any time: use `id`")
    items: list[Item]


class Change(BaseModel):
    """One place where the neutral wording has other words than the narrator."""

    text: str = Field(description="The narrator's words. Empty if words were only added")
    replacement: str = Field(description="What stands there now. Empty if the words were left out")
    sentence: str = Field(description="The narrator's sentence, verbatim")


class Diagnostic(BaseModel):
    """Something a reader should know or check."""

    level: str = Field(description="info, warning or error")
    code: str = Field(description="For programs. New codes can appear at any time")
    message: str = Field(description="For people. Can contain words of the narrative")


class Rules(BaseModel):
    """The rules used."""

    profile: str
    fingerprint: str


class WritingModel(BaseModel):
    """A model that was asked to write a part of the report."""

    step: str = Field(description="rephrase or ai_review")
    provider: str
    model: str
    outcome: str = Field(description="applied, no_change, rejected, error or not_available")
    on_this_computer: bool = Field(description="False: the text could leave the computer")


class RunRecord(BaseModel):
    """How the report was made. It says nothing about whether the report is true."""

    request_id: str
    made_at: str = Field(description="ISO 8601, UTC")
    versions: dict[str, str]
    code: str = Field(description="Fingerprint of the program files")
    rules: Rules
    options: dict[str, Any] = Field(description="Every option, defaults included")
    input: str | None = Field(description="Fingerprint of the text as processed; for a clean report, of the cleaned text")
    steps: list[str]
    writing_models: list[WritingModel] = Field(description="Empty: the rules alone wrote the report")


class Result(BaseModel):
    """
    A neutral report as data.

    It restates what a narrator said. Nothing in it is verified, and it holds no score.
    """

    format_version: str = Field(description="major.minor")
    status: str = Field(description="success, partial, refused or error")
    text: str = Field(description="The report for people. Empty if none was made")
    sections: list[Section] = Field(
        description="The report made by the rules, as data. Only sections with content. Empty in raw mode. "
        "If a model reworded the report, that wording is only in `text`: see `record.writing_models`"
    )
    sentences: list[str] | None = Field(None, description=(
        "Everything the narrator wrote, sentence by sentence and in order. Verbatim, but with straight "
        "quotation marks and without line breaks. In a clean "
        "report, with the labels. `said_in` refers to it. Missing: made before format 1.6, or no report was made"
    ))
    changes: list[Change] | None = Field(None, description=(
        "Every place where the neutral narrative has other words than the narrator, in order. Capitals and "
        "punctuation alone do not count. Missing: made before format 1.5, or no report was made"
    ))
    diagnostics: list[Diagnostic]
    record: RunRecord
    metadata: dict[str, Any] = Field(description="Exactly what the caller sent. Not checked for names")

    @classmethod
    def from_report(cls, report: Report) -> Result:
        """The public form of a report that was just made."""
        return cls(
            format_version=FORMAT_VERSION,
            status=report.status,
            text=report.text,
            sections=[Section.model_validate(s.model_dump()) for s in report.result.sections],
            sentences=[" ".join(s.text.split()) for s in report.result.segments] if report.text else None,
            changes=_changes(report),
            diagnostics=[Diagnostic(level=d.level.value, code=d.code, message=d.message) for d in report.diagnostics],
            record=RunRecord.model_validate(report.record.as_dict()),
            metadata=report.metadata,
        )

    @classmethod
    def from_json(cls, data: str | bytes) -> Result:
        """
        Read a saved result, also one with fields from a later minor version.

        Raises:
            ValueError: It is not a result, or its major version is another one.
        """
        content = json.loads(data)
        version = content.get("format_version") if isinstance(content, dict) else None
        if not isinstance(version, str):
            raise ValueError("Not a FactualReport result: it has no format_version")
        if version.split(".")[0] != FORMAT_VERSION.split(".")[0]:
            raise ValueError(f"This result has format {version}; this program reads {FORMAT_VERSION}")
        return cls.model_validate(content)


def _changes(report: Report) -> list[Change] | None:
    if not report.text:
        return None
    narrative = next((s.items[0].text for s in report.result.sections if s.id == "narrative" and s.items), None)
    if narrative is None:
        narrative = report.result.rendered_text or ""
    return [Change(**c._asdict()) for c in find_changes(report.result.segments, narrative)]


def schema() -> dict[str, Any]:
    """The JSON Schema of a result. It allows unknown fields, so that a later minor version still fits."""
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "x-format-version": FORMAT_VERSION,
        **Result.model_json_schema(),
        "x-sections": SECTIONS,
    }

