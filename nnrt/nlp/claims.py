"""
Fit rules that reword what the narrator says someone did.

"He attacked me" can become "he made physical contact with me", with the
original word listed beside it. The same rewrite is wrong almost everywhere else:

    I never attacked him.     -> I never made physical contact with him.  (a new claim)
    I attacked him.           -> softens the narrator's own admission
    He said I attacked him.   -> misreports what he said

So these rules apply only where the narrator asserts it about someone else.

The same holds for nouns that name an offence: "It was a cover-up" is an
accusation, "It was not a cover-up" and "I was accused of theft" are not.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from nnrt.nlp.factuality import Factuality, assess_factuality, is_quoted
from nnrt.nlp.modifiers import NEEDS_MANNER, Edit, Fit
from nnrt.nlp.voice import passive_agent, passive_auxiliaries, subject

if TYPE_CHECKING:
    from collections.abc import Sequence

    from spacy.tokens import Doc, Token

_FIRST_PERSON = {"i", "we"}
_DETERMINERS = {"det", "poss"}
_DEFINITE = {"the", "this", "that", "these", "those"}
# "I reported the theft", "a victim of assault": attributed already, or no accusation
_ATTRIBUTES_OFFENCE = {
    "accuse", "charge", "convict", "report", "investigate", "allege", "suspect", "arrest",
    "deny", "acquit", "sue", "prosecute", "plead", "indict", "commit", "accusation",
    "allegation", "complaint", "investigation", "conviction", "count", "claim", "victim",
    "survivor", "suspicion", "call", "describe", "label", "guilty", "innocent",
}
# "The fraud scheme" is an accusation, "the fraud department" is not.
_EVENT_NOUNS = {"incident", "scheme", "scandal", "plot", "operation", "episode", "campaign"}
_ATTRIBUTED_ALREADY = {"alleged", "attempted", "suspected", "reported", "apparent", "so-called"}
# Another rule marks these: "an allegedly unlawful assault"
_JUDGED = {"illegal", "unlawful", "false", "wrongful"}
_FINDINGS = {"know", "find", "discover", "learn", "realize", "realise"}
_PROOFS = {"prove", "show", "mean", "demonstrate", "confirm", "indicate", "appear", "seem"}
_EVIDENT = {"obvious", "clear", "evident", "apparent"}
_ADMISSIONS = {"admit", "confess", "regret", "tell", "plan", "do", "make", "give", "file"}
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
    if verb.pos_ != "VERB" or verb.dep_ == "csubj" or not _is_claimed(verb):
        return _KEEP

    if word is not verb and verb.lemma_ in NEEDS_MANNER:
        # "He treated me unfairly" says little without its adverb
        if word.i < verb.i or _by_narrator(verb):
            return _KEEP
        manner = f"in a manner described as {word.lower_.removesuffix('ly')}"
        return Fit(edits=[Edit(start, end, manner)])

    if verb.dep_ in {"acomp", "oprd"} and hedges:
        return _KEEP  # "I felt harassed"

    if passive_auxiliaries(verb):
        # "I was raped" accuses nobody. "Allegedly" would only cast doubt on it.
        return _KEEP if hedges and passive_agent(verb) is None else _APPLY

    return _KEEP if _by_narrator(verb) else _APPLY


def _is_claimed(verb: Token) -> bool:
    """
    Asserted outright, or inside a claim of the narrator's own.

    "I know he lied", "which proves they lied" and "it is obvious they lied" say
    that he lied. "She said he lied" is her claim, not the narrator's.
    """
    factuality = assess_factuality(verb).value
    if factuality is not Factuality.REPORTED:
        return factuality is Factuality.ASSERTED
    if any(c.dep_ == "neg" or c.lower_ in {"if", "whether"} for c in verb.children):
        return False

    clause = verb
    while clause.dep_ != "ccomp" and clause.head.i != clause.i:
        clause = clause.head
    governor = clause.head
    if governor.lemma_ in _FINDINGS and not _by_narrator(governor):
        return False
    if governor.lemma_ in _EVIDENT:
        governor = governor.head  # "It is obvious": the clause hangs on "obvious"
    elif any(c.dep_ == "acomp" and c.lemma_ in _EVIDENT for c in governor.children):
        pass  # The same, hung on "is"
    elif governor.lemma_ not in _FINDINGS | _PROOFS:
        return False
    if governor.dep_ == "relcl":
        return True  # "..., which proves they lied" comments on the whole sentence
    return governor.i != verb.i and _is_claimed(governor)


def fit_offence(
    doc: Doc, start: int, end: int, *, hedges: bool, others: Sequence[tuple[int, int]] = ()
) -> Fit:
    """
    Decide how to attribute a noun that names an offence.

    "It was theft" -> "It was described as theft"
    "The theft took an hour" -> "The alleged theft took an hour"

    Args:
        hedges: True if the rule adds "alleged", False if it has a neutral word
        others: Spans of every offence in the text. "The alleged fraud and theft"
            attributes both.
    """
    span = doc.char_span(start, end, alignment_mode="expand")
    if span is None or not len(span):
        return _KEEP
    noun = span.root
    if noun.pos_ == "AUX":  # The span is a whole clause: "This was racial profiling"
        noun = next((c for c in noun.children if c.dep_ == "attr"), noun)
    if (noun.pos_ in {"VERB", "AUX"} and noun.tag_ != "VBG") or is_quoted(noun):
        return _KEEP
    first = noun
    if noun.dep_ in {"compound", "nmod", "amod"}:
        if noun.head.lemma_ not in _EVENT_NOUNS:
            return _KEEP  # "the murder trial"
        first = noun.head

    modifiers = [c for n in {noun, first} for c in n.children if c.i < noun.i]
    if any(c.lower_ in _ATTRIBUTED_ALREADY | _JUDGED and c.i < span.start for c in modifiers):
        return _KEEP
    if any(c.dep_ in _DETERMINERS and c.lower_ in {"no", "any", "my", "our"} for c in modifiers):
        return _KEEP
    before = doc.text[:start].rstrip().lower()
    if before.endswith(("described as", "described as a", "described as an", "alleged")):
        return _KEEP

    while first.dep_ == "conj" and first.head.pos_ in {"NOUN", "PROPN"}:
        first = first.head
        if any(s <= first.idx < e for s, e in others):
            return _KEEP

    if first.dep_ == "attr" and first.head.lemma_ == "be":
        be = first.head
        if _by_narrator(be) or not _is_claimed(be):
            return _KEEP
        there_is = any(c.dep_ == "expl" for c in be.children)
        if first is noun and not there_is:
            at = noun.left_edge.idx
            return Fit(edits=[Edit(at, at, "described as ")])
    elif not _is_accusation(first, bare=not any(c.dep_ in _DETERMINERS | {"amod"} for c in modifiers)):
        return _KEEP

    if not hedges:
        return _APPLY
    return Fit(edits=[Edit(start, start, "alleged ")])


def _is_accusation(noun: Token, *, bare: bool) -> bool:
    """Does the sentence around the noun state the offence as the narrator's own claim?"""
    is_subject = noun.dep_ in {"nsubj", "nsubjpass"}
    if is_subject and bare:
        return False  # "Theft is common"
    if noun.head.lower_ == "about" and noun.head.head.lemma_ == "be":
        return False  # "The movie was about a robbery"

    governor = noun
    while governor.head.i != governor.i:
        governor = governor.head
        if not is_subject and governor.lemma_.lower() in _ATTRIBUTES_OFFENCE:
            return False
        if any(c.dep_ == "det" and c.lower_ == "no" for c in governor.children):
            return False  # "There was no evidence of fraud"
        if governor.pos_ in {"VERB", "AUX"}:
            break
    if governor.pos_ not in {"VERB", "AUX"}:
        return True
    if governor.lemma_ in _ADMISSIONS and _by_narrator(governor):
        return False
    if _is_claimed(governor):
        return True
    # "The theft was never solved", "to hide their crimes": still says that there was one
    presupposed = any(c.lower_ in _DEFINITE or c.dep_ == "poss" for c in noun.children)
    factuality = assess_factuality(governor).value
    return presupposed and factuality in {Factuality.DENIED, Factuality.UNREALIZED}


def _by_narrator(verb: Token) -> bool:
    actor = subject(verb)
    if actor is None and verb.dep_ in {"pcomp", "pobj", "advcl", "xcomp"}:
        # "I apologized for lying": whoever apologized also lied
        governor = verb.head if verb.dep_ in {"advcl", "xcomp"} else verb.head.head
        actor = subject(governor)
    return actor is not None and actor.lower_ in _FIRST_PERSON
