"""
Fit a word-level rewrite to the sentence around it.

Policy rules remove or reframe loaded words ("brutal", "deliberately"). On
their own they cannot see what the sentence needs, so a blind edit can break it
or change what it says:

    They were brutal.                 -> They were.
    The aggressive officer shouted.   -> The described as aggressive officer...
    I did not deliberately hit him.   -> I did not hit him.

This module looks at the parse and decides, for each matched word, whether to
apply the rule as written, to apply a fitted edit, or to leave the word alone.
Keeping the narrator's word is always preferred to changing what they said.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from ntnrt.nlp.accusing_words import is_accusing
from ntnrt.nlp.assertions import is_claimed
from ntnrt.nlp.factuality import is_quoted

if TYPE_CHECKING:
    from spacy.tokens import Doc, Token

_ADJECTIVES = {
    "corrupt", "corrupted", "psychotic", "psycho", "insane", "crazy", "brutal", "vicious",
    "ruthless", "suspicious", "aggressive", "threatening", "intimidating", "hostile",
    "erratic", "reckless", "careless", "violent", "sadistic", "racist", "sexist", "homophobic",
    "dishonest", "abusive", "criminal",
}
_PERSON_NOUNS = {
    "maniac", "monster", "sadist", "fascist", "liar", "thief", "thieve", "murderer", "rapist",
    "abuser", "crook", "scammer", "stalker", "predator", "pedophile", "bigot", "criminal",
}
_MANNER = {
    "brutally": "brutal", "viciously": "vicious", "ruthlessly": "ruthless",
    "savagely": "savage", "mercilessly": "merciless",
}

# Something a court or a check could settle: "an allegedly fraudulent loan". The others
# are opinions: "a man described as cruel".
_CHECKABLE = {
    "fraudulent", "illegal", "unlawful", "criminal", "wrongful", "deceptive", "misleading",
    "bogus", "forged", "fake", "phony", "sham", "corrupt", "defamatory", "discriminatory",
    "retaliatory", "illegitimate",
}

# "He acted.", "He treated me.": these verbs say little without their manner.
NEEDS_MANNER = {"act", "behave", "treat"}
_NEEDS_SIMILE = {"be", "look", "feel"} | NEEDS_MANNER

_DEGREE = {"completely", "totally", "utterly"}

_NEGATORS = {
    "not", "n't", "n’t", "never", "no", "neither", "nor", "hardly", "barely", "without",
}
_DEFINITE = {"the", "this", "that", "these", "those"}
_FIRST_PERSON = {"i", "we"}
_ATTRIBUTIVE = {"amod", "compound", "nmod"}
_PREDICATIVE = {"acomp", "attr"}
# From a modifier up to its verb. Subjects and clauses are outside a verb's negation.
_NEGATION_PATH = {
    "advmod", "amod", "acomp", "attr", "npadvmod", "prep", "pobj", "conj", "dobj",
    "oprd", "compound", "nmod", "det", "xcomp", "dative",
}
_ALREADY_ATTRIBUTED = re.compile(r"\bdescribed as (?:[\w-]+,? ){0,5}$", re.IGNORECASE)


@dataclass(frozen=True)
class Edit:
    """Replace ``text[start:end]`` with ``replacement``."""

    start: int
    end: int
    replacement: str


@dataclass
class Fit:
    """What to do with one matched word."""

    apply_rule: bool = False                         # Use the rule's own replacement
    edits: list[Edit] = field(default_factory=list)  # Use these instead; empty keeps the word


_RULE = Fit(apply_rule=True)
_KEEP = Fit()


def fit_modifiers(doc: Doc, spans: Sequence[tuple[int, int, bool]]) -> list[Fit]:
    """
    Decide how to rewrite each matched span.

    Args:
        doc: Parse of the text the spans refer to
        spans: (start, end, removes) character spans; ``removes`` is True if the
            rule deletes the word and False if it reframes it

    Returns:
        One Fit per span, in order
    """
    tokens = [_span_root(doc, start, end) for start, end, _ in spans]
    matched = {t.i for t in tokens if t is not None}
    moved: dict[int, list[Token]] = {}
    fits = []

    for token, (start, end, removes) in zip(tokens, spans, strict=True):
        if token is None:
            fits.append(_RULE)
        elif is_quoted(token) or _is_negated(token):
            # A quote is verbatim, and without its modifier a denial denies more:
            # "I did not deliberately hit him" is not "I did not hit him".
            fits.append(_KEEP)
        elif re.search(r"\s", doc.text[start:end]) and not is_accusing(doc.text[start:end], "quality"):
            is_label = is_accusing(doc.text[start:end], "person")  # "con man"
            fits.append(_fit_person_noun(token, start) if is_label else _fit_phrase(token))
        elif (token.lower_ in _ADJECTIVES and not _is_noun_criminal(token)) or is_accusing(token.lower_, "quality") or (removes and token.pos_ == "ADJ"):
            fits.append(_fit_adjective(token, matched, removes, moved))
        elif _is_person_label(token):
            fits.append(_fit_person_noun(token, token.idx))
        else:
            fits.append(_fit_other(token))

    # "a hostile, aggressive tone" -> "a tone described as hostile and aggressive"
    for noun_index, adjectives in moved.items():
        adjectives.sort(key=lambda a: a.i)
        words = " and ".join(_with_degree(a) for a in adjectives)
        noun = doc[noun_index]
        noun_end = noun.idx + len(noun.text)
        first = next(i for i, t in enumerate(tokens) if t is not None and t.i == adjectives[0].i)
        fits[first].edits.append(Edit(noun_end, noun_end, f" described as {words}"))

    return fits


def _span_root(doc: Doc, start: int, end: int) -> Token | None:
    span = doc.char_span(start, end, alignment_mode="expand")
    return span.root if span is not None and len(span) else None


def _is_negated(token: Token) -> bool:
    """True if a negation takes scope over the modifier."""
    current = token
    while True:
        if any(c.i < token.i and c.lower_ in _NEGATORS for c in current.children):
            return True

        if current.pos_ in {"VERB", "AUX"} and current is not token:
            if current.dep_ == "pcomp":
                return current.head.lower_ == "without"
            shares_negation = current.dep_ == "conj" and current.tag_ == "VB"
            if current.dep_ != "xcomp" and not shares_negation:
                return False
        elif current.pos_ in {"NOUN", "PROPN"} and current.dep_ != "attr":
            # "I did not see the brutal cop" denies the seeing, not the brutality.
            if any(c.lower_ in _DEFINITE or c.dep_ == "poss" for c in current.children):
                return False

        if current.dep_ not in _NEGATION_PATH or current.head.i == current.i:
            return False
        current = current.head
        if current.lower_ in _NEGATORS and current.i < token.i:
            return True


def _fit_adjective(
    token: Token, matched: set[int], removes: bool, moved: dict[int, list[Token]]
) -> Fit:
    before = token.doc.text[: token.idx]
    if _ALREADY_ATTRIBUTED.search(before) or before.lower().endswith("beyond "):
        return _KEEP

    # "He was threatening me": a verb, not a description
    if token.pos_ == "VERB" and any(c.dep_ in {"dobj", "ccomp"} for c in token.children):
        auxiliaries = [c for c in token.children if c.dep_ == "aux" and c.lemma_ == "be"]
        return _RULE if auxiliaries and not _about_narrator(token) else _KEEP

    # "brutal and aggressive": the first adjective carries the role of both
    chain = [token]
    while chain[-1].dep_ == "conj" and chain[-1].head.pos_ in {"ADJ", "VERB", "NOUN"}:
        if chain[-1].head.dep_ in _ATTRIBUTIVE | _PREDICATIVE | {"conj"}:
            chain.append(chain[-1].head)
        else:
            break
    first = chain[-1]

    noun = first.head if first.dep_ in _ATTRIBUTIVE else _noun_after(token)
    if noun is not None and not removes and first.dep_ in _ATTRIBUTIVE:
        together = [first, *(c for c in first.subtree if c.dep_ == "conj" and c.pos_ == "ADJ")]
        if any(t.lower_ in _CHECKABLE for t in together):
            # "an unfair or deceptive act" -> "an allegedly unfair or deceptive act"
            earlier = any(t.i in matched and t.i < token.i for t in together)
            return _KEEP if earlier else _alleged(token)
    if noun is not None and token.lower_ in _CHECKABLE and not removes:
        return _alleged(token)
    if noun is not None:
        degree = [c for c in token.children if c.dep_ == "advmod" and c.i < token.i]
        if any(c.tag_ in {"RBS", "RBR"} or c.lower_ in {"too", "as", "so"} for c in degree):
            return _KEEP  # "the most cruel thing anyone has done"
        if not removes:
            moved.setdefault(noun.i, []).append(token)
        return Fit(edits=[_deletion(token)])

    if first.dep_ in _PREDICATIVE and first.head.lemma_ == "be":
        if _about_narrator(first.head):
            return _KEEP  # The narrator's own admission is not a description by others
        if _is_general_rule(first) or _is_felt(first.head):
            return _KEEP
        if token.lower_ == "suspicious" and any(c.lower_ in {"of", "about"} for c in token.children):
            return _KEEP  # "He was suspicious of me": what he felt, not what he was
        if not is_claimed(first.head):
            return _KEEP  # "He said I was corrupt", "Was he corrupt?"
        if any(t.i in matched for t in chain[1:]):
            return _KEEP  # Covered by the "described as" put before the first adjective
        return Fit(edits=[_attribution(token)])

    # "He became violent", "he looked aggressive", "drove me crazy"
    return _KEEP


def _alleged(adjective: Token) -> Fit:
    """"a fraudulent loan" -> "an allegedly fraudulent loan"."""
    before = adjective.nbor(-1).lower_ if adjective.i else ""
    if before in {"alleged", "allegedly", "any", "no", "possibly", "potentially", "possible"}:
        return _KEEP  # "tell me about any fraudulent charges" claims none
    return Fit(edits=[insertion(adjective.doc, adjective.idx, "allegedly")])


def insertion(doc: Doc, at: int, word: str) -> Edit:
    """Put ``word`` before the token at ``at``: "a fraud" -> "an alleged fraud"."""
    article = next((t for t in doc if t.idx + len(t.text_with_ws) == at), None)
    if article is not None and article.lower_ == "a":
        return Edit(article.idx, at, f"{article.text}n {word} ")
    return Edit(at, at, f"{word} ")


def _is_felt(verb: Token) -> bool:
    """"I feel this is unfair" says already whose view it is."""
    return verb.dep_ == "ccomp" and verb.head.lemma_ in {"feel", "think", "believe"} and _about_narrator(verb.head)


def _is_general_rule(adjective: Token) -> bool:
    """"It is illegal for a collector to call at work" accuses nobody yet."""
    be = adjective.head
    return be.tag_ == "VBZ" and any(c.lower_ == "it" for c in be.children) and any(
        c.lower_ == "to" and c.tag_ == "TO" for c in adjective.doc[adjective.i + 1 : be.sent.end]
    )


def _noun_after(token: Token) -> Token | None:
    """The noun in "the brutal, psychotic cops", which parsers often misread."""
    doc = token.doc
    if token.i == 0 or doc[token.i - 1].pos_ not in {"DET", "ADJ"}:
        return None
    for following in doc[token.i + 1 :]:
        if following.pos_ in {"NOUN", "PROPN"}:
            return following
        if following.pos_ != "ADJ" and following.lower_ not in {",", "and"}:
            return None
    return None


def _is_noun_criminal(token: Token) -> bool:
    """"He is a criminal", as opposed to "What he did was criminal"."""
    return token.lower_ == "criminal" and token.pos_ == "NOUN"


def _is_person_label(token: Token) -> bool:
    return token.lower_.rstrip("s") in _PERSON_NOUNS or is_accusing(token.lower_, "person")


def _fit_person_noun(token: Token, label_start: int) -> Fit:
    """``label_start`` is where the label begins: "con" in "con man"."""
    if _ALREADY_ATTRIBUTED.search(token.doc.text[: token.idx]):
        return _KEEP
    if token.dep_ in _ATTRIBUTIVE:
        return Fit(edits=[_deletion(token)])
    if token.dep_ == "appos":  # "Officer Smith, a known abuser, came"
        return Fit(edits=[_attribution(token)])
    if token.dep_ == "attr" and token.head.lemma_ == "be":
        if _about_narrator(token.head) or not is_claimed(token.head):
            return _KEEP
        return Fit(edits=[_attribution(token)])
    if token.dep_ == "conj":
        # "He is a liar and a thief": one description, attributed once
        first = token
        while first.dep_ == "conj" and first.head.pos_ in {"NOUN", "PROPN", "ADJ"}:
            first = first.head
        if first.dep_ in _PREDICATIVE and first.head.lemma_ == "be":
            attributed = _is_person_label(first) or first.lower_ in _ADJECTIVES
            if attributed or _about_narrator(first.head):
                return _KEEP
            return Fit(edits=[_attribution(token)])
    if token.head.lower_ == "like" and token.head.dep_ == "prep":
        if token.head.head.lemma_ in _NEEDS_SIMILE:
            return _KEEP
        start = token.head.idx  # Drop all of "like a maniac"
        return Fit(edits=[Edit(start, token.idx + len(token.text), "")])
    if token.dep_ == "oprd" or token.head.lower_ in {"like", "as"}:
        return _KEEP
    neutral = "individuals" if token.lower_.endswith("s") or token.tag_ == "NNS" else "individual"
    return Fit(edits=[Edit(label_start, token.idx + len(token.text), neutral)])


def _fit_phrase(token: Token) -> Fit:
    """'on purpose', 'like an animal', 'with impunity'."""
    return _KEEP if token.head.lemma_ in _NEEDS_SIMILE else _RULE


def _fit_other(token: Token) -> Fit:
    following = token.doc[token.i + 1] if token.i + 1 < len(token.doc) else None
    if token.pos_ == "ADV" and following is not None and following.lower_ in {"enough", "not"} and (
        following.lower_ == "enough" or token.head == following
    ):
        return _KEEP  # "pulled hard enough", "absolutely not"
    if token.lower_ in _DEGREE and token.dep_ == "advmod" and token.i > token.head.i:
        return _KEEP  # "letting it dry completely"
    if token.head.i == token.i and token.pos_ != "VERB":
        return _KEEP  # "Absolutely." is the whole sentence
    if token.lower_ == "torture" and token.tag_ in {"VB", "VBP"}:
        return _KEEP
    if token.lower_ in _MANNER and token.head.lemma_ in NEEDS_MANNER:
        if token.i < token.head.i:
            return _KEEP
        manner = f"in a manner described as {_MANNER[token.lower_]}"
        return Fit(edits=[Edit(token.idx, token.idx + len(token.text), manner)])
    return _RULE


def _about_narrator(verb: Token) -> bool:
    return any(
        c.dep_ in {"nsubj", "nsubjpass"} and c.lower_ in _FIRST_PERSON for c in verb.children
    )


def _attribution(token: Token) -> Edit:
    """Insert 'described as' before the whole phrase: 'described as so brutal'."""
    start = token.left_edge.idx
    return Edit(start, start, "described as ")


def _with_degree(adjective: Token) -> str:
    """"very cruel" in "a very cruel man"."""
    degree = [c.text for c in adjective.children if c.dep_ == "advmod" and c.i < adjective.i]
    return " ".join([*degree, adjective.text])


def _deletion(token: Token) -> Edit:
    """
    Delete an attributive word with its degree ("very") and the comma or 'and' that
    joined it to the next. "An unethical doctor" becomes "A doctor".
    """
    end = token.idx + len(token.text)
    following = re.match(r"(?:\s*,\s*|\s+)(?:and\s+)?", token.doc.text[end:])
    end += following.end() if following else 0
    first = next((c for c in token.children if c.dep_ == "advmod" and c.i < token.i), token)
    start = first.idx
    article = token.doc[first.i - 1] if first.i else None
    if article is not None and article.lower_ == "an" and token.doc.text[end : end + 1].lower() not in set("aeiou"):
        return Edit(article.idx, end, f"{article.text[0]} ")
    return Edit(start, end, "")
