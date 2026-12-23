"""
Conservative pronoun resolution for event actors.

Naming the wrong person is worse than naming nobody, so a pronoun is resolved
only when the narrative leaves exactly one candidate:

- "he"/"she": one gender-compatible person in the same sentence before the
  pronoun, otherwise in the sentence before it. Unnamed people ("my brother")
  count as candidates and block resolution.
- "they": "Officers" only when police are the last group of people mentioned.

Names come from the entities extracted from the narrative, never from a list.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from spacy.tokens import Span, Token

FEMALE_PRONOUNS = {"she", "her", "hers", "herself"}

_FEMALE_TITLES = {"mrs", "ms", "miss", "madam"}
_MALE_TITLES = {"mr", "sir"}

# First names are weak evidence; they only rule a candidate out for the
# opposite pronoun. Job titles say nothing about gender.
_MALE_FIRST_NAMES = {
    "marcus", "michael", "james", "john", "robert", "david", "william",
    "richard", "joseph", "thomas", "charles", "daniel",
}
_FEMALE_FIRST_NAMES = {
    "patricia", "sarah", "amanda", "jennifer", "mary", "linda", "elizabeth",
    "barbara", "susan", "jessica", "karen", "nancy",
}

_POLICE_NOUNS = {"officer", "cop", "police", "deputy", "sergeant", "detective", "trooper"}
_PERSON_NOUNS = _POLICE_NOUNS | {
    "man", "woman", "guy", "boy", "girl", "kid", "child", "person", "people",
    "neighbor", "neighbour", "friend", "brother", "sister", "father", "mother",
    "son", "daughter", "husband", "wife", "partner", "cousin", "uncle", "aunt",
    "witness", "bystander", "stranger", "driver", "passenger", "manager", "boss",
    "employee", "coworker", "colleague", "doctor", "nurse", "paramedic", "lawyer",
    "attorney", "teacher", "student", "suspect", "supervisor", "guard", "teenager",
}
_NOT_NAMES = {"reporter", "individual (unidentified)"}


def infer_gender(label: str) -> str | None:
    """Return 'male', 'female', or None when the label does not say."""
    words = [w.strip(".,").lower() for w in label.split()]
    if any(w in _FEMALE_TITLES for w in words):
        return "female"
    if any(w in _MALE_TITLES for w in words):
        return "male"
    if any(w in _FEMALE_FIRST_NAMES for w in words):
        return "female"
    if any(w in _MALE_FIRST_NAMES for w in words):
        return "male"
    return None


class ReferentTracker:
    """Follows who has been mentioned, sentence by sentence."""

    def __init__(self, entities: list[str]):
        self._names = [e for e in entities if e and e.lower() not in _NOT_NAMES and e[0].isupper()]
        self._previous: list[str | None] = []  # None stands for an unnamed person
        self._last_group: str | None = None    # "police" | "other"

    def resolve_singular(self, pronoun: Token) -> str | None:
        """Resolve he/she to a name, or None if there is no single candidate."""
        gender = "female" if pronoun.lower_ in FEMALE_PRONOUNS else "male"
        before = pronoun.doc[pronoun.sent.start:pronoun.i]
        for people in (self._people_in(before), self._previous):
            compatible = {p for p in people if p is None or infer_gender(p) in (gender, None)}
            if compatible:
                return compatible.pop() if len(compatible) == 1 else None
        return None

    def resolve_plural(self, pronoun: Token) -> str | None:
        """Resolve they to 'Officers' when police are the last group mentioned."""
        group = self._group_in(pronoun.doc[pronoun.sent.start:pronoun.i]) or self._last_group
        return "Officers" if group == "police" else None

    def finish_sentence(self, sent: Span) -> None:
        """Record who was mentioned. Call after resolving the sentence's pronouns."""
        people = self._people_in(sent)
        if not people:
            # "He grabbed me. He yelled." - the second "he" continues the first.
            resolved = {
                name for t in sent
                if t.dep_ in {"nsubj", "nsubjpass"} and t.lower_ in {"he", "she"}
                and (name := self.resolve_singular(t))
            }
            people = list(resolved)
        self._previous = people
        self._last_group = self._group_in(sent) or self._last_group

    def _people_in(self, span: Span) -> list[str | None]:
        text = span.text
        found: list[str | None] = [n for n in self._names if self._mentions(text, n)]
        for token in span:
            if token.pos_ != "NOUN" or token.lemma_.lower() not in _PERSON_NOUNS:
                continue
            if token.tag_ == "NNS":
                continue
            # "My neighbor, Marcus Johnson" and "a woman named Patricia Chen"
            # introduce a name; they are not a second person.
            if any(t.pos_ == "PROPN" for t in token.subtree) or token.dep_ in {"appos", "attr"}:
                continue
            found.append(None)
        return found

    @staticmethod
    def _mentions(text: str, name: str) -> bool:
        surname = name.split()[-1]
        return re.search(rf"\b{re.escape(surname)}\b", text) is not None

    def _group_in(self, span: Span) -> str | None:
        group = None
        for token in span:
            if token.tag_ in {"NNS", "NNPS"} or token.lower_ in {"police", "people"}:
                lemma = token.lemma_.lower()
                if lemma in _POLICE_NOUNS or lemma.rstrip("s") in _POLICE_NOUNS:
                    group = "police"
                elif lemma in _PERSON_NOUNS:
                    group = "other"
        named_officers = [
            n for n in self._names
            if n.split()[0].lower() in _POLICE_NOUNS and self._mentions(span.text, n)
        ]
        return "police" if group is None and len(named_officers) > 1 else group
