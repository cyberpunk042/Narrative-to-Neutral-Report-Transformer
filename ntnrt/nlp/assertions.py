"""Does the narrator claim it, and is it about the narrator?"""

from __future__ import annotations

from typing import TYPE_CHECKING

from ntnrt.nlp.factuality import Factuality, assess_factuality, assess_own_clause
from ntnrt.nlp.voice import subject

if TYPE_CHECKING:
    from spacy.tokens import Token

_FIRST_PERSON = {"i", "we"}
_FINDINGS = {"know", "find", "discover", "learn", "realize", "realise"}
_PROOFS = {"prove", "show", "mean", "demonstrate", "confirm", "indicate", "appear", "seem"}
_EVIDENT = {"obvious", "clear", "evident", "apparent", "blatant"}
_SPEAKS = {
    "say", "tell", "state", "claim", "allege", "write", "add", "argue", "warn", "suggest", "explain",
    "insist", "reply", "answer", "yell", "shout", "scream", "think", "believe", "feel", "guess",
}
_STOPS = {"stop", "cease", "quit"}
_MINE = {"me", "us", "my", "our"}


def is_claimed(verb: Token) -> bool:
    """
    Asserted outright, or inside a claim of the narrator's own.

    "I know he lied", "which proves they lied" and "it is obvious they lied" say
    that he lied. "She said he lied" is her claim, not the narrator's.
    """
    if verb.dep_ in {"attr", "acomp"} and verb.head.lemma_ == "be":
        verb = verb.head  # "It was not kidnapping": the denial hangs on "was"
    if _is_comment(verb) or _is_presupposed(verb):
        return True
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


def _is_comment(verb: Token) -> bool:
    """
    The narrator's remark on what comes before it.

    "They told me I had been late, which is a complete lie" and "I told them not to
    call, as this is harassment": the last clause is not something they said.
    """
    if verb.tag_ != "VBZ" or verb.lemma_ != "be" or not assess_own_clause(verb).is_asserted:
        return False
    actor = subject(verb)
    if actor is None:
        return False
    if verb.dep_ in {"relcl", "advcl"} and actor.lower_ == "which":
        return True
    if verb.dep_ == "ccomp" and verb.i < verb.head.i:  # "This is a violation, they cannot do that"
        return actor.lower_ == "this" and verb.head.lemma_ not in _SPEAKS
    reasons = any(c.dep_ == "mark" and c.lower_ in {"as", "because", "since"} for c in verb.children)
    return verb.dep_ == "advcl" and reasons and actor.lower_ in {"this", "that", "it"}


def _is_presupposed(verb: Token) -> bool:
    """
    Taken for granted by a sentence that is itself a wish, a plan or a denial.

    "I want them to stop harassing me": they do harass the narrator.
    "I cannot get the records they falsified": they did falsify them.
    """
    if not assess_own_clause(verb).is_asserted:
        return False
    if verb.dep_ in {"xcomp", "ccomp"} and verb.tag_ == "VBG" and verb.head.lemma_ in _STOPS:
        # "She told me to stop harassing her" is what she said
        if by_narrator(verb):
            return False
        whom = [t for t in verb.subtree if t.i > verb.i and (t.dep_ == "dobj" or t.dep_ == "poss")]
        return any(t.lower_ in _MINE for t in whom)
    clause = verb
    while clause.dep_ == "conj" and clause.head.pos_ in {"VERB", "AUX"}:
        clause = clause.head
    if clause.dep_ != "relcl":
        return False
    known = any(c.lower_ in {"the", "this", "that", "these", "those"} or c.dep_ == "poss" for c in clause.head.children)
    return known and assess_factuality(verb).value in {Factuality.UNREALIZED, Factuality.HYPOTHETICAL}


def by_narrator(verb: Token) -> bool:
    actor = subject(verb)
    if actor is None and verb.dep_ in {"pcomp", "pobj", "advcl", "xcomp"}:
        # "I apologized for lying": whoever apologized also lied
        governor = verb.head if verb.dep_ in {"advcl", "xcomp"} else verb.head.head
        actor = subject(governor)
    return actor is not None and actor.lower_ in _FIRST_PERSON
