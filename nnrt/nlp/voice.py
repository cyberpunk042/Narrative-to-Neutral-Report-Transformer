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


def outer_clause(verb: Token) -> Token | None:
    """
    The verb that "went" belongs to in "I realized it was a scam and went to my bank".

    The parser joins it to "was", but "it" does not go to a bank: whoever realized did.
    """
    if verb.dep_ != "conj" or verb.tag_ != "VBD" or any(c.dep_ in {"nsubj", "nsubjpass"} for c in verb.children):
        return None
    inner = verb.head
    while inner.dep_ == "conj" and not any(c.dep_ in {"nsubj", "expl"} for c in inner.children):
        inner = inner.head
    if inner.dep_ not in {"ccomp", "relcl"} or inner.lemma_ not in {"be", "seem", "appear", "look"}:
        return None
    if not any(c.dep_ in {"nsubj", "expl"} and c.lower_ in {"it", "there", "that", "which", "this"} for c in inner.children):
        return None
    acts = any(c.dep_ == "dobj" for c in verb.children) or verb.lemma_ in {"go", "come", "leave", "drive", "walk"}
    outer = inner.head
    while outer.pos_ != "VERB" and outer.head.i != outer.i:
        outer = outer.head
    who = any(c.dep_ == "nsubj" and c.lower_ in {"i", "we", "he", "she", "they"} for c in outer.children)
    return outer if acts and who and outer.tag_ == "VBD" else None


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
        if (outer := outer_clause(current)) is not None:
            current = outer
            continue
        finite = current.tag_ == "VBD"
        current = current.head
        bare = current.tag_ == "VB" and current.dep_ in {"xcomp", "ccomp"}  # "I helped carry it and opened"
        if finite and (bare or any(c.dep_ == "aux" and c.tag_ == "TO" for c in current.children)):
            current = current.head  # "he threatened to kill me and stole my wallet"
