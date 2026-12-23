"""Who the narrator says someone is to them: "my supervisor, Karen Doyle"."""

from __future__ import annotations

import re
from typing import NamedTuple

# Letters of every alphabet with capitals, for use inside [...]: "Łukasz", "Ayşe", "Nguyễn", "Олег"
_LETTERS = [chr(c) for c in (*range(0x41, 0x590), *range(0x1E00, 0x2000)) if chr(c).isalpha()]
UPPER = "".join(c for c in _LETTERS if c.isupper())
LOWER = "".join(c for c in _LETTERS if c.islower())

RELATIONS = (
    "aunt|boss|boyfriend|brother|carer|caseworker|classmate|co-worker|colleague|coworker|cousin|"
    "daughter|dad|doctor|employee|employer|ex-boyfriend|ex-girlfriend|ex-husband|ex-wife|father|"
    "fiance|fiancee|flatmate|friend|girlfriend|grandfather|grandmother|husband|landlady|landlord|"
    "lawyer|attorney|manager|mom|mother|mum|neighbor|neighbour|nephew|niece|nurse|partner|"
    "roommate|sister|social worker|son|stepfather|stepmother|student|supervisor|teacher|tenant|"
    "therapist|uncle|wife"
)
_MY_RELATION = re.compile(
    rf"\b[Mm]y\s+(?:(?:best|old|older|younger|next-door|former|ex)\s+)?({RELATIONS}),?\s+"
    r"(?:(?:Mr|Mrs|Ms|Dr)\.?\s+|Miss\s+)?"
    rf"([{UPPER}][{LOWER}]+(?:[ '-][{UPPER}][{LOWER}]+)*)"
)


class Relation(NamedTuple):
    relation: str
    name: str
    start: int
    end: int


def find_relations(text: str) -> list[Relation]:
    """Every "my <relation> <Name>" in the text, with the span of the name."""
    return [
        Relation(m.group(1), m.group(2), m.start(2), m.end(2))
        for m in _MY_RELATION.finditer(text)
    ]
