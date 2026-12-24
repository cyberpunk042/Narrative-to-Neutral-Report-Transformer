"""Active or passive: who did it, and who was it done to?"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from spacy.tokens import Token


def passive_auxiliaries(verb: Token) -> list[Token]:
    """
    The auxiliaries that make ``verb`` passive ("was", "had been"), or [].

    In "I was handcuffed and searched" both verbs are passive and share "was".
    """
    own = [c for c in verb.children if c.dep_ in {"aux", "auxpass"} and c.i < verb.i]
    if any(c.dep_ == "auxpass" for c in own):
        return own
    has_subject = any(c.dep_ in {"nsubj", "nsubjpass"} for c in verb.children)
    if verb.dep_ == "conj" and verb.tag_ == "VBN" and not own and not has_subject:
        return passive_auxiliaries(verb.head)
    return []


def passive_agent(verb: Token) -> Token | None:
    """The "by" noun of a passive verb: Smith in "I was hit by Officer Smith"."""
    for child in verb.children:
        if child.dep_ == "agent":
            return next((c for c in child.children if c.dep_ == "pobj"), None)
    return None


def subject(verb: Token) -> Token | None:
    """The grammatical subject, own or shared by coordination ("he came and left")."""
    current = verb
    while True:
        subjects = [c for c in current.children if c.dep_ in {"nsubj", "nsubjpass"}]
        if subjects:
            # Two subjects are a misreading: "On Monday, 2017 I called". The nearest acts.
            return next((s for s in reversed(subjects) if s.i < current.i), subjects[0])
        if current.dep_ != "conj":
            return None
        finite = current.tag_ == "VBD"
        current = current.head
        if finite and any(c.dep_ == "aux" and c.tag_ == "TO" for c in current.children):
            current = current.head  # "he threatened to kill me and stole my wallet"
