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

from ntnrt.nlp.voice import outer_clause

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
    # "He almost hit me": he did not. "He barely touched me" is not "he touched me".
    "almost", "nearly", "practically", "virtually", "hardly", "barely", "scarcely",
}
_NEGATORS = {"not", "n't", "n’t", "never", "nobody", "none", "neither", "nor"}
_NEVER_NOUNS = {"time", "point", "occasion", "circumstance", "way", "means", "stage"}
_NEGATIVE_PREPOSITIONS = {"without"}
_UNREALIZED_PREPOSITIONS = {"instead", "from"}
_REPORTING_VERBS = {
    "accuse", "suspect", "charge", "blame", "cite", "arrest", "convict", "report", "deny",
}
_REPORTING_NOUNS = {
    "claim", "accusation", "allegation", "report", "rumor", "rumour", "idea",
    "belief", "suggestion", "statement", "assertion", "story", "impression", "lie",
}


# "I told him I did not do it", "I swear I did not": the narrator's own words.
_NARRATOR_COMMITS = {
    "say", "tell", "state", "explain", "insist", "repeat", "maintain", "swear",
    "promise", "know", "yell", "shout", "scream", "reply", "answer",
}
_OPINION = {"think", "believe", "suppose", "guess", "imagine", "feel"}
_SAYS_OR_THINKS = _NARRATOR_COMMITS | _OPINION | _REPORTING_VERBS | {
    "claim", "allege", "write", "add", "argue", "warn", "suggest", "admit", "confirm", "agree", "note",
    "testify", "recall", "remember", "hear", "read", "learn", "assume", "hope", "wish", "seem", "appear",
    "assert", "inform", "advise", "complain", "whisper", "ask", "indicate", "mention", "announce",
}
_CERTAIN = {"sure", "certain", "positive"}
_FIRST_PERSON = {"i", "we"}


def assess_factuality(verb: Token) -> FactualityResult:
    """Classify how the narrator commits to the event expressed by ``verb``."""
    if is_quoted(verb):
        return FactualityResult(Factuality.QUOTED)

    local = _assess_own_clause(verb)
    if local.value is Factuality.DENIED:
        # "Smith said I did not cooperate" is Smith's claim, not a denial.
        outer = _assess_embedding(verb)
        return local if outer.is_asserted or _narrator_commits(verb) else outer
    if not local.is_asserted:
        return local

    # A question asserts nothing, whichever verb we look at.
    if verb.sent.text.rstrip(" \"'”’").endswith("?"):
        return FactualityResult(Factuality.QUESTION, "?")

    return _assess_embedding(verb)


def assess_own_clause(verb: Token) -> FactualityResult:
    """The same, looking only at the verb's own clause and not at what contains it."""
    if is_quoted(verb):
        return FactualityResult(Factuality.QUOTED)
    if verb.sent.text.rstrip(" \"'”’").endswith("?"):
        return FactualityResult(Factuality.QUESTION, "?")
    return _assess_own_clause(verb)


def assess_denial(verb: Token) -> str | None:
    """
    Does the narrator say that this did not happen, and whose conduct is it about?

    Returns "reporter" ("I did not hit him", "I deny hitting him"), "other"
    ("he never told me why"), or None when the narrator denies nothing here.
    A denial made by someone else ("he said he did not hit me") is None.
    """
    if verb.sent.text.rstrip(" \"'”’").endswith("?"):
        return None
    if verb.lemma_.lower() == "deny":
        return "reporter" if assess_factuality(verb).is_asserted and _is_narrator(verb) else None
    if assess_factuality(verb).value is not Factuality.DENIED:
        return None
    if verb.lemma_.lower() in _OPINION and any(c.dep_ == "ccomp" for c in verb.children):
        return None  # "I do not think he looked" is an opinion about him
    return "reporter" if _is_narrator(verb) else "other"


def _is_narrator(verb: Token) -> bool:
    """True if the verb's subject, own or shared by coordination, is I/we."""
    current = verb
    while True:
        subjects = [c for c in current.children if c.dep_ in {"nsubj", "nsubjpass"}]
        if subjects:
            return subjects[0].lower_ in _FIRST_PERSON
        if current.dep_ != "conj":
            return False
        current = current.head


def _narrator_commits(verb: Token) -> bool:
    """True if the clause is embedded only in the narrator's own assertion."""
    clause = verb
    while clause.dep_ == "conj":
        clause = clause.head
    if clause.dep_ != "ccomp":
        return False
    governor = clause.head
    if governor.lemma_.lower() in _CERTAIN:
        governor = governor.head  # "I am sure": the subject hangs on "am"
    elif governor.lemma_.lower() not in _NARRATOR_COMMITS:
        return False
    if not _is_narrator(governor):
        return False
    if any(c.dep_ == "nsubjpass" for c in governor.children):
        return False
    if not _assess_own_clause(governor).is_asserted:
        return False
    return _assess_embedding(governor).is_asserted


def _assess_own_clause(verb: Token) -> FactualityResult:
    """Cues attached directly to the verb."""
    children = list(verb.children)
    if _is_had_he(verb):
        return FactualityResult(Factuality.HYPOTHETICAL, "had")

    # "Nor was I called", "I was never late or missed a payment"
    joined = [c for c in (*verb.lefts, *(verb.head.rights if verb.dep_ == "conj" else ()))
              if c.dep_ in {"cc", "preconj"} and c.i < verb.i]
    first = min([verb, *(c for c in verb.lefts if c.dep_ in {"aux", "auxpass"})], key=lambda t: t.i)
    if any(c.lower_ == "nor" for c in joined) or first.i and first.nbor(-1).lower_ == "nor":
        return FactualityResult(Factuality.DENIED, "nor")
    if verb.dep_ == "conj" and any(c.lower_ == "or" for c in joined) and not any(
        c.dep_ in {"nsubj", "nsubjpass"} for c in children
    ):
        shared = _assess_own_clause(verb.head)
        if shared.value is Factuality.DENIED:
            return shared

    # "I did not hit or push him": a bare second verb shares the first one's
    # auxiliaries, and therefore its negation and modality.
    # So does the second participle of "it should have been pulled and tagged".
    if verb.dep_ == "conj" and verb.tag_ in {"VB", "VBN"} and verb.head.tag_ == verb.tag_ and not any(
        c.dep_ in {"aux", "auxpass", "nsubj", "nsubjpass"} for c in children
    ):
        shared = _assess_own_clause(verb.head)
        if not shared.is_asserted:
            return shared

    for child in children:
        word = child.lower_

        if child.dep_ == "mark" and word in _CONDITIONAL_MARKS:
            return FactualityResult(Factuality.HYPOTHETICAL, word)
        if child.dep_ == "neg" or (child.dep_ in {"advmod", "preconj"} and word in _NEGATORS):
            return FactualityResult(Factuality.DENIED, word)
        if word == "longer" and child.dep_ == "advmod" and any(c.lower_ == "no" for c in child.children):
            return FactualityResult(Factuality.DENIED, "no longer")
        if child.dep_ == "mark" and (word == "like" or word in {"if", "though"} and child.i and child.nbor(-1).lower_ == "as"):
            return FactualityResult(Factuality.UNCERTAIN, word)  # "It looks like the account was opened"
        if child.dep_ in {"nsubj", "nsubjpass", "dobj"} and _is_negative_phrase(child):
            return FactualityResult(Factuality.DENIED, child.text)
        if child.dep_ in {"advmod", "amod"} and word in _HEDGES:
            return FactualityResult(Factuality.UNCERTAIN, word)
        if child.dep_ in {"aux", "auxpass"} and word in _HYPOTHETICAL_MODALS and child.tag_ == "MD":
            return FactualityResult(Factuality.HYPOTHETICAL, word)
        if child.dep_ == "prep" and any(
            c.lemma_.lower() in {"dream", "nightmare", "imagination"} for c in child.children
        ):
            return FactualityResult(Factuality.HYPOTHETICAL, child.text)
        if word == "ever" and child.dep_ == "advmod":
            return FactualityResult(Factuality.DENIED if _has_no_time(verb) else Factuality.UNCERTAIN, word)
        if child.dep_ in {"prep", "npadvmod"} and _is_never(child):
            return FactualityResult(Factuality.DENIED, child.text)
        if word == "according":
            return FactualityResult(Factuality.REPORTED, "according to")

    return _ASSERTED


def _is_had_he(verb: Token) -> bool:
    """"Had the bag been sealed, we would have taken it": it was not."""
    sent = verb.sent
    return (
        len(sent) > 1 and sent[0].lower_ == "had" and not sent.text.rstrip().endswith("?")
        and sent[1].pos_ in {"DET", "PRON", "NOUN", "PROPN", "ADJ"}
    )


def _is_never(phrase: Token) -> bool:
    """"at no time", "on no occasion", "in no way", "by no means"."""
    return any(
        noun.lemma_.lower() in _NEVER_NOUNS and any(c.lower_ == "no" for c in noun.children)
        for noun in (phrase, *phrase.children)
    )


def _has_no_time(verb: Token) -> bool:
    """"At no time was I ever told", wherever the parser hangs the phrase."""
    return any(_is_never(token) for token in verb.sent if token.dep_ in {"prep", "npadvmod"} and token.i < verb.i)


def _is_negative_phrase(noun: Token) -> bool:
    """'nobody', 'no one', 'no officer', 'neither officer'."""
    if noun.lower_ in _NEGATORS | {"nothing", "noone"}:
        return True
    return any(c.dep_ in {"det", "neg"} and c.lower_ in {"no", "neither"} for c in noun.children)


def _assess_embedding(verb: Token) -> FactualityResult:
    """Walk up the parse and check every clause that contains the verb."""
    current = verb
    while True:
        dep = current.dep_
        # "They said they would not; that I had been given another offer"
        if dep in {"ROOT", "conj", "parataxis", "dep"} and any(
            c.dep_ == "mark" and c.lower_ == "that" for c in current.children
        ):
            return FactualityResult(Factuality.REPORTED, "that")
        if current.head.i == current.i:
            return _ASSERTED
        head = current.head

        if (outer_verb := outer_clause(current)) is not None:
            result = _assess_own_clause(outer_verb)
            if result.value in {Factuality.REPORTED, Factuality.UNCERTAIN}:
                return result
            current = outer_verb
            continue

        # "He threatened to kill me and stole my wallet": a finite verb cannot be
        # joined to an infinitive, so it belongs to the clause above ("threatened").
        if dep == "conj" and current.tag_ == "VBD" and (
            _is_infinitive(head) or head.tag_ == "VB" and head.dep_ in {"xcomp", "ccomp"}
        ):
            current = head.head
            continue

        # "She said they had called, plus the bag had flown before": still what she said
        if dep == "conj" and head.lemma_.lower() in _NARRATOR_COMMITS and not _is_narrator(head) and any(
            c.dep_ == "cc" and c.lower_ == "plus" for c in head.children
        ):
            return FactualityResult(Factuality.REPORTED, head.text)

        if _is_run_on(current):
            return _ASSERTED
        if dep in {"ccomp", "xcomp", "csubj", "csubjpass"}:
            result = _assess_complement(current, head)
            if not result.is_asserted:
                return result
        elif dep == "acl" and head.lemma_.lower() in _REPORTING_NOUNS:
            return FactualityResult(Factuality.REPORTED, head.text)
        elif dep == "pcomp" or (dep == "pobj" and current.pos_ == "VERB"):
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


def _is_run_on(clause: Token) -> bool:
    """
    "I went to the branch, it was closed": two sentences, not something "it" said.

    "He hit me, she said" has the same shape, but its second verb says or thinks.
    """
    governor = clause.head
    if clause.dep_ != "ccomp" or clause.i > governor.i or governor.lemma_.lower() in _SAYS_OR_THINKS:
        return False
    if any(c.dep_ == "mark" for c in clause.children) or not any(
        c.dep_ in {"nsubj", "nsubjpass"} for c in clause.children
    ):
        return False
    who = next((c for c in governor.children if c.dep_ in {"nsubj", "nsubjpass"}), None)
    between = clause.doc[clause.i + 1 : who.i] if who is not None and who.i > clause.i else ()
    return any(t.text in {",", ";", "-", "--", "–", "—"} for t in between)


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
    if "quote_ranges" in doc.user_data:
        stored: list[tuple[int, int]] = doc.user_data["quote_ranges"]
        return stored
    ranges: list[tuple[int, int]] = []
    start: int | None = None
    for token in doc:
        spaced = token.text == "'" and token.i + 1 < len(doc) and token.nbor(1).text == "'"
        if (token.text == "''" or spaced) and start is not None:
            ranges.append((start, token.i))  # Written " like this ''
            start = None
            continue
        if not any(mark in token.text for mark in '"“”'):
            continue
        if start is None:
            start = token.i
        else:
            ranges.append((start, token.i))
            start = None
    doc.user_data["quote_ranges"] = ranges
    return ranges
