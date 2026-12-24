"""Does the narrator claim it, and is it about the narrator?"""

from __future__ import annotations

from typing import TYPE_CHECKING

from nnrt.nlp.factuality import Factuality, assess_factuality
from nnrt.nlp.voice import subject

if TYPE_CHECKING:
    from spacy.tokens import Token

_FIRST_PERSON = {"i", "we"}
_FINDINGS = {"know", "find", "discover", "learn", "realize", "realise"}
_PROOFS = {"prove", "show", "mean", "demonstrate", "confirm", "indicate", "appear", "seem"}
_EVIDENT = {"obvious", "clear", "evident", "apparent"}


def is_claimed(verb: Token) -> bool:
    """
    Asserted outright, or inside a claim of the narrator's own.

    "I know he lied", "which proves they lied" and "it is obvious they lied" say
    that he lied. "She said he lied" is her claim, not the narrator's.
    """
    if verb.dep_ in {"attr", "acomp"} and verb.head.lemma_ == "be":
        verb = verb.head  # "It was not kidnapping": the denial hangs on "was"
    factuality = assess_factuality(verb).value
    if factuality is not Factuality.REPORTED:
        return factuality is Factuality.ASSERTED
    if any(c.dep_ == "neg" or c.lower_ in {"if", "whether"} for c in verb.children):
        return False

    clause = verb
    while clause.dep_ != "ccomp" and clause.head.i != clause.i:
        clause = clause.head
    governor = clause.head
    if governor.lemma_ in _FINDINGS and not by_narrator(governor):
        return False
    if governor.lemma_ in _EVIDENT:
        governor = governor.head  # "It is obvious": the clause hangs on "obvious"
    elif any(c.dep_ == "acomp" and c.lemma_ in _EVIDENT for c in governor.children):
        pass  # The same, hung on "is"
    elif governor.lemma_ not in _FINDINGS | _PROOFS:
        return False
    if governor.dep_ == "relcl":
        return True  # "..., which proves they lied" comments on the whole sentence
    return governor.i != verb.i and is_claimed(governor)


def by_narrator(verb: Token) -> bool:
    actor = subject(verb)
    if actor is None and verb.dep_ in {"pcomp", "pobj", "advcl", "xcomp"}:
        # "I apologized for lying": whoever apologized also lied
        governor = verb.head if verb.dep_ in {"advcl", "xcomp"} else verb.head.head
        actor = subject(governor)
    return actor is not None and actor.lower_ in _FIRST_PERSON
