"""
Event factuality — does the narrator actually assert that this happened?

Event extraction reduces a clause to ``actor + verb + target``. That reduction
is only safe when the narrator asserts the clause as something that occurred.
Without this check, all of these collapse to "Reporter hit Officer Smith":

    I did not hit Officer Smith.              -> denied
    Officer Jones said I hit Officer Smith.   -> reported
    If I had hit Officer Smith, ...           -> hypothetical
    I wanted to hit Officer Smith.            -> unrealized
    Maybe I hit Officer Smith.                -> uncertain

The check walks from the verb to the root of its dependency parse. Each step
through a clausal complement asks whether the governing verb commits the
narrator to the embedded clause ("I saw him hit me") or not ("he said I hit
him"). Unknown governors are treated as non-committal: wrongly leaving an event
out of OBSERVED EVENTS keeps the original wording elsewhere in the report,
whereas wrongly including it invents a fact.

The result is only as good as the parse; it is a guard, not a proof.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from spacy.tokens import Doc, Token


class Factuality(StrEnum):
    """How the narrator commits to an event."""

    ASSERTED = "asserted"          # Narrator states that it happened
    DENIED = "denied"              # Narrator states that it did not happen
    REPORTED = "reported"          # Attributed to someone else's words or to a belief
    HYPOTHETICAL = "hypothetical"  # Conditional or modal
    UNREALIZED = "unrealized"      # Wanted, attempted, ordered, purpose
    UNCERTAIN = "uncertain"        # Hedged ("maybe", "allegedly")
    QUESTION = "question"          # Asked, not stated
    QUOTED = "quoted"              # Inside quotation marks


@dataclass(frozen=True)
class FactualityResult:
    """Factuality of one verb, with the word that decided it."""

    value: Factuality
    cue: str | None = None

    @property
    def is_asserted(self) -> bool:
        return self.value is Factuality.ASSERTED


_ASSERTED = FactualityResult(Factuality.ASSERTED)

# "I saw/heard/felt him do it": the narrator vouches for the embedded event.
_PERCEPTION = {"see", "watch", "notice", "witness", "observe", "feel", "hear", "film", "record"}

# "He started/kept/managed to do it", "he made me do it": it happened.
_IMPLICATIVE = {
    "start", "begin", "continue", "keep", "proceed", "manage", "happen", "finish",
    "make", "let", "come", "go", "end",
}

_CONDITIONAL_MARKS = {"if", "unless", "whether", "lest"}
_HYPOTHETICAL_MODALS = {
    "would", "could", "might", "may", "should", "must", "can", "will", "shall",
    "'d", "’d", "'ll", "’ll", "ca", "wo",
}
_HEDGES = {
    "maybe", "perhaps", "possibly", "probably", "allegedly", "supposedly",
    "apparently", "reportedly", "presumably", "purportedly", "seemingly",
}
_NEGATORS = {"not", "n't", "n’t", "never", "nobody", "none", "neither", "nor"}
_NEGATIVE_PREPOSITIONS = {"without"}
_UNREALIZED_PREPOSITIONS = {"instead", "from"}
_REPORTING_VERBS = {
    "accuse", "suspect", "charge", "blame", "cite", "arrest", "convict", "report", "deny",
}
_REPORTING_NOUNS = {
    "claim", "accusation", "allegation", "report", "rumor", "rumour", "idea",
    "belief", "suggestion", "statement", "assertion", "story", "impression", "lie",
}


def assess_factuality(verb: Token) -> FactualityResult:
    """Classify how the narrator commits to the event expressed by ``verb``."""
    if is_quoted(verb):
        return FactualityResult(Factuality.QUOTED)

    local = _assess_own_clause(verb)
    if not local.is_asserted:
        return local

    # A question asserts nothing, whichever verb we look at.
    if verb.sent.text.rstrip(" \"'”’").endswith("?"):
        return FactualityResult(Factuality.QUESTION, "?")

    return _assess_embedding(verb)


def _assess_own_clause(verb: Token) -> FactualityResult:
    """Cues attached directly to the verb."""
    children = list(verb.children)

    # "I did not hit or push him": a bare second verb shares the first one's
    # auxiliaries, and therefore its negation and modality.
    if verb.dep_ == "conj" and verb.tag_ == "VB" and not any(c.dep_ == "aux" for c in children):
        shared = _assess_own_clause(verb.head)
        if not shared.is_asserted:
            return shared

    for child in children:
        word = child.lower_

        if child.dep_ == "mark" and word in _CONDITIONAL_MARKS:
            return FactualityResult(Factuality.HYPOTHETICAL, word)
        if child.dep_ == "neg" or (child.dep_ in {"advmod", "preconj"} and word in _NEGATORS):
            return FactualityResult(Factuality.DENIED, word)
        if child.dep_ in {"nsubj", "nsubjpass", "dobj"} and _is_negative_phrase(child):
            return FactualityResult(Factuality.DENIED, child.text)
        if child.dep_ in {"advmod", "amod"} and word in _HEDGES:
            return FactualityResult(Factuality.UNCERTAIN, word)
        if child.dep_ in {"aux", "auxpass"} and word in _HYPOTHETICAL_MODALS and child.tag_ == "MD":
            return FactualityResult(Factuality.HYPOTHETICAL, word)
        if word == "according":
            return FactualityResult(Factuality.REPORTED, "according to")

    return _ASSERTED


def _is_negative_phrase(noun: Token) -> bool:
    """'nobody', 'no one', 'no officer', 'neither officer'."""
    if noun.lower_ in _NEGATORS | {"nothing", "noone"}:
        return True
    return any(c.dep_ in {"det", "neg"} and c.lower_ in {"no", "neither"} for c in noun.children)


def _assess_embedding(verb: Token) -> FactualityResult:
    """Walk up the parse and check every clause that contains the verb."""
    current = verb
    while current.head.i != current.i:
        head = current.head
        dep = current.dep_

        if dep in {"ccomp", "xcomp", "csubj", "csubjpass"}:
            result = _assess_complement(current, head)
            if not result.is_asserted:
                return result
        elif dep == "acl" and head.lemma_.lower() in _REPORTING_NOUNS:
            return FactualityResult(Factuality.REPORTED, head.text)
        elif dep == "pcomp":
            result = _assess_prepositional(head)
            if not result.is_asserted:
                return result
        elif dep in {"advcl", "acl", "relcl"} and _is_infinitive(current):
            return FactualityResult(Factuality.UNREALIZED, "to")

        # The containing "clause" can be hypothetical or attributed as a whole:
        # "According to Jones, I ran and pushed him". Its negation is not inherited
        # ("I did not run when he pushed me" asserts the push).
        if head.pos_ in {"VERB", "AUX"} and dep in {"conj", "ccomp", "xcomp"}:
            outer = _assess_own_clause(head)
            attributed = outer.value in {Factuality.REPORTED, Factuality.UNCERTAIN}
            if attributed or (not outer.is_asserted and dep != "conj"):
                return outer
        current = head

    return _ASSERTED


def _assess_complement(clause: Token, governor: Token) -> FactualityResult:
    lemma = governor.lemma_.lower()

    # "I was so scared I froze": a result clause, not a belief.
    if governor.pos_ == "ADJ" and any(c.lower_ in {"so", "such"} for c in governor.children):
        return _ASSERTED
    if lemma in _PERCEPTION:
        # "I heard him shout" is perception; "I heard that he shouted" is hearsay.
        has_that = any(c.dep_ == "mark" and c.lower_ == "that" for c in clause.children)
        if lemma == "hear" and (has_that or clause.tag_ in {"VBD", "VBZ", "VBP"}):
            return FactualityResult(Factuality.REPORTED, governor.text)
        return _ASSERTED
    if lemma in _IMPLICATIVE:
        return _ASSERTED
    if clause.dep_ == "xcomp" and (_is_infinitive(clause) or clause.tag_ == "VB"):
        return FactualityResult(Factuality.UNREALIZED, governor.text)
    return FactualityResult(Factuality.REPORTED, governor.text)


def _assess_prepositional(prep: Token) -> FactualityResult:
    if prep.lower_ in _NEGATIVE_PREPOSITIONS:
        return FactualityResult(Factuality.DENIED, prep.text)
    if prep.lower_ in _UNREALIZED_PREPOSITIONS or prep.head.lower_ == "instead":
        return FactualityResult(Factuality.UNREALIZED, prep.text)
    governor = prep.head.lemma_.lower()
    if governor in _REPORTING_VERBS or governor in _REPORTING_NOUNS:
        return FactualityResult(Factuality.REPORTED, prep.head.text)
    return _ASSERTED


def _is_infinitive(verb: Token) -> bool:
    return any(c.dep_ == "aux" and c.tag_ == "TO" for c in verb.children)


def is_quoted(token: Token) -> bool:
    """True if the token sits inside a closed pair of double quotes."""
    return any(start < token.i < end for start, end in _quote_ranges(token.doc))


def _quote_ranges(doc: Doc) -> list[tuple[int, int]]:
    ranges: list[tuple[int, int]] = []
    start: int | None = None
    for token in doc:
        if not any(mark in token.text for mark in '"“”'):
            continue
        if start is None:
            start = token.i
        else:
            ranges.append((start, token.i))
            start = None
    return ranges
