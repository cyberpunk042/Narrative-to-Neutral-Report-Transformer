"""
The details that a report leaves out: who stands behind "Officer 1".

They hold who and what number, never what somebody is accused of. Handle them
with more care than the report: they are a short list of names.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Detail:
    """One person or number, and the label that stands for it in the report."""

    label: str                # "Officer 1", "[Badge 1]"
    kind: str                 # person, number, organization, place, date, vehicle, description or sentence
    said: tuple[str, ...]     # Every form the narrator used, in order
    title: str | None = None  # People: "Officer"
    type: str | None = None  # All but people: badge, hospital, street, age, ...
    of: str | None = None  # A badge: the label of the person who wears it, if the narrative says so


@dataclass(frozen=True)
class Mention:
    """One place in the labelled narrative, and the narrator's words for it."""

    start: int
    end: int
    said: str
    labels: tuple[str, ...]  # Two or more, if the narrative does not settle who is meant


@dataclass(frozen=True)
class SeparatedDetails:
    """Everything that was taken out of one narrative."""

    details: tuple[Detail, ...]
    mentions: tuple[Mention, ...]
