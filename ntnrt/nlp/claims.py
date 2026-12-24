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

from ntnrt.nlp.assertions import by_narrator, is_claimed
from ntnrt.nlp.factuality import Factuality, assess_factuality, is_quoted
from ntnrt.nlp.modifiers import NEEDS_MANNER, Edit, Fit, insertion
from ntnrt.nlp.voice import passive_agent, passive_auxiliaries

if TYPE_CHECKING:
    from collections.abc import Sequence

    from spacy.tokens import Doc, Token

_DETERMINERS = {"det", "poss"}
_DEFINITE = {"the", "this", "that", "these", "those"}
# "I reported the theft", "a victim of assault": attributed already, or no accusation
ATTRIBUTES_OFFENCE = {
    "accuse", "charge", "convict", "report", "investigate", "allege", "suspect", "arrest",
    "deny", "acquit", "sue", "prosecute", "plead", "indict", "commit", "accusation",
    "allegation", "complaint", "investigation", "conviction", "count", "claim", "victim",
    "survivor", "suspicion", "solve", "penalty", "finding", "identify", "call", "describe", "label", "guilty", "innocent",
}
# "The fraud scheme" is an accusation, "the fraud department" is not.
_EVENT_NOUNS = {"incident", "scheme", "scandal", "plot", "operation", "episode", "campaign"}
ALREADY_DOUBTED = {"possibly", "potentially", "apparently", "supposedly", "allegedly", "alleged"}
_ATTRIBUTED_ALREADY = {"alleged", "allegedly", "attempted", "suspected", "reported", "apparent", "so-called"}
# Another rule marks these: "an allegedly unlawful assault"
_JUDGED = {"illegal", "unlawful", "false", "wrongful"}
_ADMISSIONS = {"admit", "confess", "regret", "tell", "plan", "do", "make", "give", "file"}
_APPLY = Fit(apply_rule=True)
_KEEP = Fit()


def adjective_of(adverb: str) -> str:
    """"fraudulently" -> "fraudulent", "sneakily" -> "sneaky", "despicably" -> "despicable"."""
    for ending, instead in (("ily", "y"), ("bly", "ble"), ("ly", "")):
        if adverb.endswith(ending):
            return adverb.removesuffix(ending) + instead
    return adverb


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

    if is_quoted(word):
        return _KEEP
    if hedges and len(span) > 1 and word.tag_ != "VBD" and span[-1].lower_ == "breaking":
        return _hedge(span[0], span.start_char)  # "a law breaking collector", which parsers often misread
    if word.dep_ in {"amod", "acl"}:  # "fabricated charges", "a lie fabricated to..."
        return _hedge(word, span.start_char) if hedges else _KEEP
    if word.pos_ == "ADV" and word.i < word.head.i and (word.head.dep_ == "amod" or _is_before_noun(word)):
        return _hedge(word, word.idx)  # "this allegedly illegally reported information"

    verb = word.head if word.pos_ == "ADV" else word
    if verb.pos_ == "ADJ" and word is not verb and word.i < verb.i:
        be = verb.head  # "Their actions are negligently non-compliant"
        plain = verb.dep_ == "acomp" and be.lemma_ == "be" and is_claimed(be) and not by_narrator(be)
        return _hedge(word, word.idx) if plain else _KEEP

    if verb.pos_ != "VERB" or verb.dep_ == "csubj" or not is_claimed(verb):
        return _KEEP

    if word is not verb and verb.lemma_ in NEEDS_MANNER:
        # "He treated me unfairly" says little without its adverb
        if word.i < verb.i or by_narrator(verb):
            return _KEEP
        manner = f"in a manner described as {adjective_of(word.lower_)}"
        return Fit(edits=[Edit(start, end, manner)])

    if word is not verb and word.i > verb.i:
        # "My card was used fraudulently": without the adverb this accuses nobody
        if by_narrator(verb):
            return _KEEP
        manner = f"in a manner alleged to be {adjective_of(word.lower_)}"
        return Fit(edits=[Edit(start, end, manner)])

    if verb.dep_ in {"acomp", "oprd"} and hedges and passive_agent(verb) is None:
        return _KEEP  # "I felt harassed"

    if passive_auxiliaries(verb) or passive_agent(verb) is not None:
        # "I was raped" accuses nobody. "Allegedly" would only cast doubt on it.
        return _KEEP if hedges and passive_agent(verb) is None else _APPLY

    if by_narrator(verb):
        return _KEEP
    before = verb.nbor(-1) if verb.i else None
    if before is not None and hedges and word is verb and before in verb.children and before.lower_.endswith("ly"):
        # "allegedly willfully breaching", not "willfully allegedly breaching"
        return Fit(edits=[Edit(before.idx, before.idx, "allegedly ")])
    return _APPLY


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
    if noun.dep_ in {"compound", "nmod", "amod"} and noun.head.i >= span.end:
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

    if first.dep_ in {"attr", "acomp"} and first.head.lemma_ == "be":
        be = first.head
        if by_narrator(be) or not is_claimed(be):
            return _KEEP
        there_is = any(c.dep_ == "expl" for c in be.children)
        if first is noun and not there_is:
            at = noun.left_edge.idx
            return Fit(edits=[Edit(at, at, "described as ")])
    elif not _is_accusation(first, bare=not any(c.dep_ in _DETERMINERS | {"amod"} for c in modifiers)):
        return _KEEP

    if not hedges:
        return _APPLY
    at = min([start, *(c.idx for c in noun.children if c.dep_ in {"amod", "compound"} and c.idx < start)])
    return Fit(edits=[insertion(doc, at, "alleged")])  # "alleged moral corruption"


def _is_before_noun(adverb: Token) -> bool:
    """"This illegally reported information", which parsers often read as a clause."""
    if not adverb.i or adverb.i + 2 >= len(adverb.doc):
        return False
    article, participle, noun = adverb.nbor(-1), adverb.nbor(1), adverb.nbor(2)
    return article.tag_ in {"DT", "PRP$"} and participle.tag_ in {"VBN", "VBD"} and noun.pos_ in {"NOUN", "PROPN"}


def _hedge(word: Token, at: int) -> Fit:
    """Put "allegedly" there, unless the narrator already doubts it: "possibly illegal"."""
    if word.i and word.nbor(-1).lower_ in ALREADY_DOUBTED:
        return _KEEP
    return Fit(edits=[insertion(word.doc, at, "allegedly")])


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
        named_so = governor.lemma_ != "call" or noun.dep_ != "pobj"  # not "call about the theft"
        if not is_subject and named_so and governor.lemma_.lower() in ATTRIBUTES_OFFENCE:
            return False
        if any(c.dep_ == "det" and c.lower_ == "no" for c in governor.children):
            return False  # "There was no evidence of fraud"
        if governor.pos_ in {"VERB", "AUX"}:
            break
    if governor.pos_ not in {"VERB", "AUX"}:
        return True
    if governor.lemma_ in _ADMISSIONS and by_narrator(governor):
        return False
    if is_claimed(governor):
        return True
    # "The theft was never solved", "to hide their crimes": still says that there was one
    presupposed = any(c.lower_ in _DEFINITE or c.dep_ == "poss" for c in noun.children)
    factuality = assess_factuality(governor).value
    return presupposed and factuality in {
        Factuality.DENIED, Factuality.UNREALIZED, Factuality.HYPOTHETICAL,
    }
