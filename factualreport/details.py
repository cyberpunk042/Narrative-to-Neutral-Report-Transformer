"""
The detached part of a report: who "Officer 1" is, and what "Hospital 1" and "[Badge 1]" stand for.

It is made only if ``Options(details=…)`` asks for it, and is never part of the
report, its JSON, its record or a log. It holds what the narrator wrote, never
what somebody is accused of.

**It is a short list of names. Handle it with more care than the report.**
A report without it is not anonymous either: the events can give a person away.

The format follows the same rules as the result format, see factualreport/result.py.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import TYPE_CHECKING, Any

from pydantic import BaseModel, Field

from ntnrt.nlp.clean_report import PLURAL_TITLES, ROLE_TITLES

if TYPE_CHECKING:
    from ntnrt.ir.details import SeparatedDetails

DETAILS_VERSION = "1.0"
SCHEMA_FILE = Path(__file__).parent / "schema" / f"details-{DETAILS_VERSION}.json"
WARNING = (
    "This file says who and what the labels of a report stand for. "
    "Keep it apart from the report, and handle it with more care."
)

_TITLES = {t.capitalize(): t for t in (*ROLE_TITLES.values(), "Person")}
_ONE = re.compile(rf"\b(?P<title>{'|'.join(_TITLES)})[ ](?P<number>\d+)\b(?![\]\d])")
_SEVERAL = re.compile(
    rf"\b(?P<title>{'|'.join(PLURAL_TITLES)})[ ](?P<numbers>\d+(?:(?:,[ ]|,?[ ](?:and|or)[ ])\d+)*)\b", re.IGNORECASE
)


class Detail(BaseModel):
    """One person, number, place or other detail, and the label that stands for it."""

    label: str = Field(description='As printed in the report: "Officer 1", "[Badge 1]"')
    kind: str = Field(description=(
        "person, number, organization, place, date, vehicle, description, or sentence (one in another language, "
        "which the report leaves out). Later versions can add more"
    ))
    said: list[str] = Field(description="Every form the narrator used, in order")
    title: str | None = Field(None, description="People: the title the narrator gave them")
    type: str | None = Field(None, description="All but people: badge, phone, hospital, street, time, age and others")
    of: str | None = Field(None, description="A badge: the label of the person who wears it, if the narrative says so")


class Mention(BaseModel):
    """One place in the labelled narrative (`Report.source`)."""

    start: int
    end: int
    said: str = Field(description="The narrator's words that stood here")
    labels: list[str] = Field(description="Two or more, if the narrative does not settle who is meant")


class Details(BaseModel):
    """Everything that was taken out of one report."""

    details_version: str = DETAILS_VERSION
    warning: str = WARNING
    report_id: str = Field(description="The `request_id` in the record of the report it belongs to")
    details: list[Detail]
    mentions: list[Mention]

    def __repr__(self) -> str:
        """Without the names: a repr ends up in logs."""
        return f"Details(report_id={self.report_id!r}, {len(self.details)} details)"

    __str__ = __repr__

    @classmethod
    def from_result(cls, report_id: str, found: SeparatedDetails) -> Details:
        """The public form of what NTNRT separated."""
        return cls(
            report_id=report_id,
            details=[Detail(
                label=d.label, kind=d.kind, said=list(d.said), title=d.title, type=d.type, of=d.of,
            ) for d in found.details],
            mentions=[Mention(start=m.start, end=m.end, said=m.said, labels=list(m.labels)) for m in found.mentions],
        )

    def join(self, text: str) -> str:
        """
        Put the names and numbers back into a report, or into any text with its labels.

        Each label becomes the longest form the narrator used, with the title. "Reporter" stays.
        """
        longest = {d.label: max(d.said, key=len) for d in self.details if d.kind != "sentence"}
        people = {
            d.label.split()[-1]: longest[d.label] for d in self.details if d.kind == "person" and d.label != "Reporter"
        }

        known = {d.label for d in self.details if d.kind == "person"}

        def one(match: re.Match[str]) -> str:
            name = people.get(match["number"])
            if name is None:
                return match.group()
            return name if match["title"] == "Person" else f"{match['title']} {name}"

        def several(match: re.Match[str]) -> str:
            if not set(re.findall(r"\d+", match["numbers"])) <= people.keys():
                return match.group()
            return f"{match['title']} " + re.sub(r"\d+", lambda m: people[m.group()], match["numbers"])

        # In one go, so that a name that was just put in is never read as a label
        others = "|".join(re.escape(label) + r"(?!\d)" for label in longest if label not in known) or r"(?!)"
        every = re.compile(rf"(?P<other>{others})|(?P<several>{_plain(_SEVERAL)})|(?P<one>{_plain(_ONE)})", re.IGNORECASE)

        def replace(match: re.Match[str]) -> str:
            words = match.group()
            if match["other"]:
                said = longest.get(words, words)
                # "The Mill Road Clinic" began a sentence there, but not here
                starts = re.search(r"(?:^|[.!?:\n\"“]\s*)$", text[: match.start()])
                return said if starts else re.sub(r"^(The|An?) ", lambda m: m.group().lower(), said)
            if found := _SEVERAL.fullmatch(words):
                return several(found)
            found = _ONE.fullmatch(words)
            return one(found) if found else words

        return every.sub(replace, text)

    def restore(self, source: str) -> str:
        """
        The narrative exactly as told, from the labelled one (`Report.source`).

        Only its accents are in their usual form (Unicode NFC).

        Raises:
            ValueError: These details belong to another text.
        """
        out, position = [], 0
        for mention in self.mentions:
            printed = source[mention.start : mention.end]
            is_sentence = any(d.label in mention.labels and d.kind == "sentence" for d in self.details)
            fits = printed == mention.said or (printed.strip() == "") == is_sentence
            if len(printed) != mention.end - mention.start or not fits:
                raise ValueError("These details do not belong to this text")
            out += [source[position : mention.start], mention.said]
            position = mention.end
        return "".join([*out, source[position:]])

    def to_json(self, indent: int | None = 2) -> str:
        """For a file of its own, apart from the report."""
        return self.model_dump_json(indent=indent, exclude_none=True)

    @classmethod
    def from_json(cls, data: str | bytes) -> Details:
        """
        Read saved details, also from a later minor version.

        Raises:
            ValueError: It is no details file, or its major version is another one.
        """
        content = json.loads(data)
        version = content.get("details_version") if isinstance(content, dict) else None
        if not isinstance(version, str):
            raise ValueError("Not a details file: it has no details_version")
        if version.split(".")[0] != DETAILS_VERSION.split(".")[0]:
            raise ValueError(f"These details have format {version}; this program reads {DETAILS_VERSION}")
        return cls.model_validate(content)


def _plain(pattern: re.Pattern[str]) -> str:
    """Without group names, to use it inside another pattern."""
    return re.sub(r"\(\?P<\w+>", "(?:", pattern.pattern)


def schema() -> dict[str, Any]:
    """The JSON Schema of a details file."""
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "x-details-version": DETAILS_VERSION,
        **Details.model_json_schema(),
    }
