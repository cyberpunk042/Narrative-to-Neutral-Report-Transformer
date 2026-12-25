"""Who is meant where in a narrative. Filled by `ntnrt.nlp.people`."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Unnamed:
    """Somebody who acts, and whom the narrative does not name: "the security guard"."""

    label: str
    noun: str
    first: int                # Where the narrative first mentions them
    owner: str | None = None  # "his partner": whose, if that is certain
    introduced: bool = False  # "a guard" or "his partner"; "the guard" alone can be somebody named
    acts: bool = False


@dataclass
class People:
    """Positions count in the narrative's sentences, joined by a space."""

    meant: dict[int, str | None] = field(default_factory=dict)
    unnamed: dict[str, Unnamed] = field(default_factory=dict)
    starts: list[int] = field(default_factory=list)
    open: dict[int, list[str]] = field(default_factory=dict)  # A pronoun that fits several people

    def at(self, segment: int, position: int | None) -> str | None:
        """The person that the word there stands for, or None if that is open."""
        if position is None:
            return None
        return self.meant.get(self.starts[segment] + position)
