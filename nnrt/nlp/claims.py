"""
Fit rules that reword what the narrator says someone did.

"He attacked me" can become "he made physical contact with me", with the
original word listed beside it. The same rewrite is wrong almost everywhere else:

    I never attacked him.     -> I never made physical contact with him.  (a new claim)
    I attacked him.           -> softens the narrator's own admission
    He said I attacked him.   -> misreports what he said

So these rules apply only where the narrator asserts it about someone else.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from nnrt.nlp.factuality import assess_factuality
from nnrt.nlp.modifiers import NEEDS_MANNER, Edit, Fit
from nnrt.nlp.voice import passive_agent, passive_auxiliaries, subject

if TYPE_CHECKING:
    from spacy.tokens import Doc, Token

_FIRST_PERSON = {"i", "we"}
_APPLY = Fit(apply_rule=True)
_KEEP = Fit()


def fit_claim(doc: Doc, start: int, end: int, *, hedges: bool) -> Fit:
    """
    Decide whether a claim rule applies to ``doc.text[start:end]``.

    Args:
        hedges: True if the rule adds "allegedly", False if it replaces or
            removes the word
    """
    span = doc.char_span(start, end, alignment_mode="expand")
    if span is None or not len(span):
        return _KEEP
    word = span.root

    if word.dep_ in {"amod", "acl"}:  # "fabricated charges", "a lie fabricated to..."
        return _APPLY if hedges else _KEEP

    verb = word.head if word.pos_ == "ADV" else word
    if verb.pos_ != "VERB" or not assess_factuality(verb).is_asserted:
        return _KEEP

    if word is not verb and verb.lemma_ in NEEDS_MANNER:
        # "He treated me unfairly" says little without its adverb
        if word.i < verb.i or _by_narrator(verb):
            return _KEEP
        manner = f"in a manner described as {word.lower_.removesuffix('ly')}"
        return Fit(edits=[Edit(start, end, manner)])

    if passive_auxiliaries(verb):
        # "I was raped" accuses nobody. "Allegedly" would only cast doubt on it.
        return _KEEP if hedges and passive_agent(verb) is None else _APPLY

    return _KEEP if _by_narrator(verb) else _APPLY


def _by_narrator(verb: Token) -> bool:
    actor = subject(verb)
    return actor is not None and actor.lower_ in _FIRST_PERSON
