"""
Find judgments the narrative leaves as the narrator wrote them.

No word list is complete, and some judgments hang on no single word:

    The clerk concealed my papers.     a weaker word, often harmless elsewhere
    She did it to punish me.           why she did it
    He knew I was innocent.            what was in his mind
    They were in on it together.       a secret agreement

Rewriting these unasked would often be wrong, so they are listed for a person to
decide. Denials, admissions, questions and other people's words are not listed.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass
from typing import TYPE_CHECKING

from nnrt.nlp.accusing_words import find_accusing_words
from nnrt.nlp.assertions import by_narrator, is_claimed
from nnrt.nlp.claims import ATTRIBUTES_OFFENCE
from nnrt.nlp.factuality import is_quoted
from nnrt.nlp.spacy_loader import get_nlp
from nnrt.nlp.voice import passive_agent, passive_auxiliaries, subject

if TYPE_CHECKING:
    from spacy.tokens import Doc, Token

ACCUSATION = "accusation or judgment"
MOTIVE = "motive or state of mind"
COLLUSION = "secret agreement"

_KINDS = ("verb", "act", "person", "quality")
_FIRST_PERSON = {"me", "us", "i", "we", "myself", "ourselves"}
# "He wanted my wallet": nobody can see what someone wants
_MIND = {
    "want", "intend", "hate", "despise", "dislike", "resent", "enjoy", "know", "hope", "care",
    "plan", "mean", "realize", "realise", "believe", "think",
}
_NEEDS_CLAUSE = {"know", "mean", "plan", "realize", "realise", "believe", "think", "care"}
# "He leaned in to tell me": the purpose shows in what he did next
_VISIBLE_PURPOSE = {
    "tell", "ask", "help", "see", "meet", "show", "give", "bring", "let", "call", "take",
    "drive", "get", "talk", "speak", "say", "inform", "treat", "examine", "check", "visit",
}
_PHRASES = {
    COLLUSION: re.compile(
        r"\b(?:in on (?:it|this|that)|in cahoots|in league|"
        r"(?<!hands )(?<!arms )(?<!wrists )behind (?:my|our|his|her|their) backs?|"
        r"looked the other way|turned a blind eye|protecting (?:each other|one another|their own))\b",
        re.IGNORECASE,
    ),
    MOTIVE: re.compile(
        r"\b(?:out to get|had it in for|has it in for|on purpose|for no reason|just because|"
        r"didn['’]t care|did not care|couldn['’]t care less|took advantage of|taking advantage of)\b",
        re.IGNORECASE,
    ),
}


@dataclass(frozen=True)
class Doubt:
    """A wording that may state a judgment as fact."""

    start: int
    end: int
    kind: str


def find_doubts(text: str, handled: Iterable[tuple[int, int]] = ()) -> list[Doubt]:
    """
    Judgments the narrator states about someone else, in order.

    Args:
        handled: Spans the narrative already rewords or attributes
    """
    doc = get_nlp()(text)
    taken = [_attributed_phrase(doc, start) if start == end else (start, end) for start, end in handled]
    found: list[Doubt] = []

    def add(start: int, end: int, kind: str) -> None:
        if not any(s < end and start < e for s, e in taken):
            taken.append((start, end))
            found.append(Doubt(start, end, kind))

    for kind, pattern in _PHRASES.items():
        for match in pattern.finditer(text):
            token = _token_at(doc, match.start(), match.end())
            if token is not None and _is_about_others(token):
                add(*match.span(), kind)

    for token in doc:
        span = _mind_or_motive(token)
        if span is not None and _is_about_others(token):
            add(*span, MOTIVE)

    for prefix in ("check-", ""):
        for kind in _KINDS:
            for start, end in find_accusing_words(text, prefix + kind):
                token = _token_at(doc, start, end)
                if token is not None and _is_about_others(token) and not _is_narrators_own(token):
                    add(start, end, ACCUSATION)

    return sorted(found, key=lambda d: d.start)


def _attributed_phrase(doc: Doc, at: int) -> tuple[int, int]:
    """The phrase after an inserted "described as" or "alleged"."""
    token = next((t for t in doc if t.idx >= at), None)
    if token is None:
        return at, at
    while token.head.i != token.i and token.head.left_edge.idx >= at and token.head.pos_ in {"NOUN", "PROPN", "ADJ"}:
        token = token.head
    last = token.right_edge
    return at, last.idx + len(last.text)


def _token_at(doc: Doc, start: int, end: int) -> Token | None:
    span = doc.char_span(start, end, alignment_mode="expand")
    return span.root if span is not None and len(span) else None


def _mind_or_motive(token: Token) -> tuple[int, int] | None:
    """The words that say what somebody wanted, knew or was after."""
    if token.pos_ != "VERB":
        return None
    actor = subject(token)
    if token.lemma_ in _MIND and actor is not None and actor.dep_ == "nsubj":
        clause = any(c.dep_ in {"ccomp", "xcomp"} for c in token.children)
        if clause or token.lemma_ not in _NEEDS_CLAUSE:
            return token.idx, token.idx + len(token.text)
        return None

    # "to punish me", "to scare us"
    to = next((c for c in token.children if c.dep_ == "aux" and c.tag_ == "TO"), None)
    if to is None or token.dep_ not in {"advcl", "xcomp"} or token.lemma_ in _VISIBLE_PURPOSE:
        return None
    if token.dep_ == "xcomp" and token.head.lemma_ != "do":
        return None  # "He tried to hit me" says what he did
    target = next((c for c in token.children if c.dep_ == "dobj"), None)
    if target is None or target.lower_ not in _FIRST_PERSON:
        return None
    return to.idx, target.idx + len(target.text)


def _is_about_others(token: Token) -> bool:
    """Does the narrator state this, as fact, about someone else?"""
    if is_quoted(token) or token.dep_ == "compound":  # "corruption allegations"
        return False
    if passive_agent(token) is not None:
        return is_claimed(token) and passive_agent(token).lower_ not in _FIRST_PERSON
    verb = token
    while verb.pos_ not in {"VERB", "AUX"} and verb.head.i != verb.i:
        verb = verb.head
    if verb.pos_ not in {"VERB", "AUX"}:
        return False
    if verb.dep_ in {"acomp", "oprd"}:
        verb = verb.head  # "I felt betrayed" is what the narrator felt
    if any(c.dep_ == "aux" and c.tag_ == "TO" for c in verb.children):
        verb = verb.head  # A purpose is claimed by whoever states the act
        if verb.pos_ not in {"VERB", "AUX"}:
            return False
    if not is_claimed(verb) or by_narrator(verb):
        return False
    if passive_auxiliaries(verb) and passive_agent(verb) is None:
        done_to = subject(verb)  # "I was humiliated" is what the narrator went through
        return done_to is None or done_to.lower_ not in _FIRST_PERSON
    return True


def _is_narrators_own(token: Token) -> bool:
    """"My guilty conscience", "accused me of negligence"."""
    if any(c.dep_ == "poss" and c.lower_ in {"my", "our"} for c in token.children):
        return True
    governor = token
    while governor.head.i != governor.i and governor.pos_ not in {"VERB", "AUX"}:
        governor = governor.head
        if governor.lower_ in {"no", "without"}:
            return True
    return governor.lemma_ in ATTRIBUTES_OFFENCE
