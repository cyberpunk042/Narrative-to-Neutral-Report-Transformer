"""
The report page: every section is written as text and noted as data in one go.

The data is what programs read. Because both come from the same call, a program
can never be told something else than the person who reads the report.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from typing import Any

from ntnrt.ir.schema_v0_1 import ReportItem, ReportSection
from ntnrt.render.verbatim import NARRATIVE_NOTE

RULE = "─" * 70

# Section ids and what they hold. Programs rely on them: see factualreport/result.py
SECTIONS = {
    "parties": "People. `group`: incident_participants, professionals or mentioned_contacts; `note`: role",
    "reference_data": "Dates, times, places, officers and numbers, as stated. `group`: kind",
    "observed_events": "Acts a camera could have shown, as the narrator tells them. Not verified. "
    "`sentence`: the one that tells it, if the line is worded otherwise",
    "unclear_events": "The same, but the narrative leaves open who or what is meant",
    "denials": "What the narrator says did not happen, verbatim. `group`: about_reporter or about_others",
    "reported_claims": "What others told the narrator",
    "reservations": "What the narrator does not simply state, verbatim. `certainty`: how it is put; `note`: the deciding word",
    "follow_up_events": "What was done afterwards",
    "items_discovered": "Things the narrator says were found. `group`: kind",
    "excerpts": "Sentences in which no clear event was found, verbatim. `note`: why, in plain words",
    "source_derived": "Results of research or comparison, verbatim",
    "state_acute": "What the narrator felt during the incident",
    "state_injury": "Injuries the narrator reports",
    "state_psychological": "Emotional effects the narrator reports",
    "state_socioeconomic": "Economic effects the narrator reports",
    "state_general": "Other things the narrator reports about themselves",
    "legal_allegations": "Legal claims by the narrator, not established facts",
    "descriptions": "The narrator's characterizations",
    "inferences": "The narrator's conclusions",
    "interpretations": "What the narrator thinks others meant or intended",
    "contested_allegations": "Claims of conspiracy or of a systemic problem",
    "medical_findings": "Medical statements the narrator cites",
    "administrative_actions": "Administrative steps, verbatim",
    "quotes": "Quotes. `speaker`: as named in the narrative; `note`: the narrator's verb",
    "quotes_unresolved": "Quotes whose speaker the narrative does not name. `note`: why",
    "unresolved_events": "The same sentences as `excerpts`, which the report prints once. `note`: why, as a code",
    "timeline": "Events in the order told, in neutral wording. `group`: day_0, day_1 …; "
    "`when`: time words, if any; `sentence`: verbatim, if the wording was changed",
    "questions": "Questions for a person to follow up. `group`: topic; `note`: priority",
    "original_wording": "Words the narrative replaces or leaves out. `replacement`: missing if left out",
    "please_check": "Words left as written that may state a judgment as fact. `note`: kind",
    "not_analyzed": "Sentences in another language, word for word. `note`: which. No other section covers them",
    "narrative": "The whole narrative in neutral wording, as one item",
}

_BULLET = "  • "
_END = "═"


class Page(list[str]):
    """The lines of a report, and its sections as data."""

    def __init__(self, segment_ids: Iterable[str] = ()) -> None:
        super().__init__()
        self.sections: list[ReportSection] = []
        self.numbers = {segment_id: number for number, segment_id in enumerate(segment_ids, 1)}

    def section(self, section_id: str, title: str) -> None:
        """Start a section."""
        if section_id not in SECTIONS:
            raise ValueError(f"Unknown section: {section_id}")
        self.extend([title, RULE])
        self.sections.append(ReportSection(id=section_id, title=title))

    def data_section(self, section_id: str, title: str, printed: bool) -> None:
        """Start a section whose lines are written together with those of another."""
        before = len(self)
        self.section(section_id, title)
        if not printed:
            del self[before:]

    def item(self, text: str, line: str | None = None, **fields: Any) -> None:
        """Write one item of the current section. `line`: how it is printed, if not as a bullet."""
        self.append(_BULLET + text if line is None else line)
        self.note(text, **fields)

    def note(self, text: str, origin: Iterable[str] = (), **fields: Any) -> None:
        """
        Note an item as data only: its lines are written separately, or cut short.

        `origin`: the IDs of the segments it comes from.
        """
        said_in = sorted({self.numbers[segment_id] for segment_id in origin if segment_id in self.numbers})
        self.sections[-1].items.append(ReportItem(text=text, said_in=said_in or None, **fields))


def edit_sections(sections: list[ReportSection], edit: Callable[[str], str]) -> None:
    """
    Repeat on the data what a later pass does to the text: `edit` is that pass.

    The pass sees the items under their section titles, because some of its rules
    depend on them. An item it removes from the report is removed here too.
    """
    items = [(section, item) for section in sections for item in section.items]
    texts = _edited(items, edit)
    if len(texts) != len(items):  # Something was removed: find out what
        texts = [text for pair in items for text in _edited([pair], edit) or [None]]
    for (section, item), text in zip(items, texts, strict=True):
        if text is not None:
            item.text = text
        elif section.id != "narrative":
            section.items.remove(item)


def _edited(items: list[tuple[ReportSection, ReportItem]], edit: Callable[[str], str]) -> list[str | None]:
    lines = []
    last = None
    for section, item in items:
        if section is not last:
            lines += [_END, section.title]
            if section.id == "narrative":
                lines.append(NARRATIVE_NOTE)
            last = section
        lines.append(_BULLET + item.text)
    page = "\n".join([*lines, _END])
    return [piece.split(f"\n{_END}")[0] for piece in edit(page).split(f"\n{_BULLET}")[1:]]
