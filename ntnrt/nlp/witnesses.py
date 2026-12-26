"""
Who the narrator says saw, heard or filmed what happened.

Being named, or being there, is not witnessing. Someone counts only if the
narrator calls them a witness, or says that they perceived the event itself:
"saw everything", "watched him push me", "filmed the arrest". A thing they saw
is not an event ("saw the letter", "saw the bruises"), and what they heard about
is not something they heard.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from ntnrt.nlp.factuality import assess_factuality, assess_own_clause
from ntnrt.nlp.observed_events import UnclearError, name_actor
from ntnrt.nlp.phrases import noun_phrase
from ntnrt.nlp.proper_names import Verdict, judge
from ntnrt.nlp.referents import PERSON_NOUNS, ReferentTracker
from ntnrt.nlp.voice import passive_agent, subject

if TYPE_CHECKING:
    from spacy.tokens import Doc, Token

_SEES = {"see", "watch", "hear", "witness", "observe"}
_RECORDS = {"film", "record", "videotape"}
_EVENTS = {
    "incident", "accident", "assault", "attack", "fight", "argument", "crash", "collision",
    "beating", "arrest", "shooting", "robbery", "theft", "encounter", "altercation",
    "confrontation", "exchange", "event", "struggle", "scuffle", "interaction", "harassment",
}
_HEARD = {"conversation", "threat", "insult", "shouting", "yelling", "screaming"}
_ALL_OF_IT = {"everything", "all", "it all"}
# "She observed it through the window": a bare "it" after a direct-perception verb is the event.
# "hear" is left out: "heard it" is often hearsay ("heard about it").
_DIRECT_PERCEPTION = {"see", "watch", "observe", "witness", "film", "record", "videotape"}
_NOT_IN_PERSON = {
    "news", "tv", "television", "video", "camera", "footage", "online", "internet", "facebook", "youtube",
}
_NOT_AN_EVENT = {"signature", "signing", "will", "document", "contract", "form", "agreement"}
_WITNESS_NOUNS = {"witness", "bystander", "onlooker", "eyewitness"}
# "saw me fall" is about the narrator; "saw me reach for my phone" is mostly said of the other side
_BEFALLS = {"fall", "slip", "trip", "collapse", "bleed", "cry", "faint", "struggle", "suffer"}
_SAYS = {"say", "tell", "confirm", "state", "report", "testify"}
_MORE_PEOPLE = {"classmate", "commuter", "shopper", "tourist"}
_HOW_MANY = {"several", "many", "few", "other", "another"}
_VAGUE = {"reporter", "witness", "witnesses", "a witness", "the witness", "the witnesses", "one witness"}


def find_witnesses(doc: Doc, names: list[str]) -> dict[str, list[int]]:
    """Names, or descriptions ("a customer"), in the order told, and where they stand. A "he" has no place."""
    referents = ReferentTracker(names)
    found: dict[str, list[int]] = {}
    previous = None
    for sent in doc.sents:
        if previous is not None:
            referents.finish_sentence(previous)
        previous = sent
        for token in sent:
            for person in _witnesses_at(token):
                try:
                    label = _label(person, referents)
                except UnclearError:
                    continue
                if label.lower() not in _VAGUE:
                    found.setdefault(label, []).extend([person.idx] if person.pos_ != "PRON" else [])
    return found


def _label(person: Token, referents: ReferentTracker) -> str:
    """A name, or a description without opinions: "some customers" for "some rude customers"."""
    if person.pos_ == "PROPN":
        # Only this one of "Ana Ruiz and Tom Hale"
        parts = [c for c in person.lefts if c.dep_ == "compound"] + [person]
        name = " ".join(t.text for t in parts)
        if (known := referents.full_name(name)) is not None:
            return known
        end = person.idx + len(person)
        if len(parts) > 1 and judge(person.doc, parts[0].idx, end) is Verdict.PERSON:
            return name
        raise UnclearError
    if (group := _group(person)) is not None:
        return f"{person.lower_} of {_label(group, referents)}"
    if person.pos_ != "NOUN" or noun_phrase(person)[:1].isupper() and referents.full_name(noun_phrase(person)):
        return name_actor(person, referents)
    owner = next((c for c in person.lefts if c.dep_ == "poss"), None)
    if owner is not None and owner.lower_ not in {"my", "our"}:
        raise UnclearError  # "his brother"
    kept = [c.lower_ for c in person.lefts if c.dep_ in {"det", "nummod", "compound"} or c.lower_ in _HOW_MANY]
    return " ".join(["Reporter's"] * (owner is not None) + kept + [person.lower_])


def _group(person: Token) -> Token | None:
    """The classmates in "two of my classmates"."""
    if person.tag_ not in {"CD", "DT", "JJ"} and person.lower_ != "one":
        return None
    of = next((c for c in person.children if c.lower_ == "of"), None)
    return next((c for c in of.children if c.dep_ == "pobj" and c.pos_ == "NOUN"), None) if of else None


def _witnesses_at(token: Token) -> list[Token]:
    if token.pos_ == "NOUN" and token.lemma_.lower() in _WITNESS_NOUNS:
        return _called_witness(token)
    if token.pos_ != "VERB" or token.lemma_.lower() not in _SEES | _RECORDS:
        return []
    if any(c.dep_ == "auxpass" for c in token.children):
        what = subject(token)
        who = passive_agent(token) if what is not None and _is_event(what, token) else None
    else:
        who = subject(token) if _perceives_event(token) else None
    if who is None or not _is_stated(token):
        return []
    speaker = _speaker(token)
    if speaker is not None and who.lower_ in {"he", "she"}:
        who = speaker  # "Marcus told me he saw it all"
    return _people(who)


def _called_witness(noun: Token) -> list[Token]:
    """ "Dana was a witness", "My witnesses are Tara and Leo", "The witness [Marcus Johnson] said ..."."""
    verb = noun.head
    if not assess_factuality(verb).is_asserted:
        return []
    if verb.lemma_ != "be":
        # "The witness [Marcus Johnson] said he saw everything": the witness noun is the
        # subject of a speech verb, and the name stands in apposition to it.
        if noun.dep_ == "nsubj" and verb.lemma_ in _SAYS:
            who = _named_in_apposition(noun)
            return _people(who) if who is not None else []
        return []
    if noun.dep_ == "attr":
        who = subject(verb)
    elif noun.dep_ == "nsubj":
        who = next((c for c in verb.children if c.dep_ == "attr"), None)
    else:
        return []
    return _people(who) if who is not None else []


def _named_in_apposition(noun: Token) -> Token | None:
    """The person named right after "witness": "witness [Marcus Johnson]", "witness — Tara Singh"."""
    for child in noun.children:
        if child.dep_ != "appos":
            continue
        # The head of the name is the token the apposition governs ("Johnson" in "[Marcus Johnson]")
        head = next((c for c in child.children if c.dep_ == "pobj" and c.pos_ == "PROPN"), None)
        if head is not None:
            return head
        for token in child.subtree:
            if token.pos_ == "PROPN" and token.dep_ != "compound":
                return token
    return None


def _people(first: Token) -> list[Token]:
    """ "Ana and Tom", without a camera or a bank."""
    if first.lower_ in {"who", "that"} and (antecedent := _antecedent(first)) is not None:
        first = antecedent
    return [t for t in [first, *first.conjuncts] if _is_person(t)]


def _antecedent(who: Token) -> Token | None:
    """The person "who" stands for, "one" in "one of the passengers who saw it"."""
    clause = who.head
    while clause.dep_ == "conj":
        clause = clause.head
    if clause.dep_ != "relcl":
        return None
    noun = clause.head
    whole = noun.head.head
    return whole if noun.dep_ == "pobj" and _group(whole) == noun else noun


def _is_person(noun: Token) -> bool:
    if (group := _group(noun)) is not None:
        return _is_person(group)
    return (
        noun.pos_ == "PROPN" or noun.lower_ in {"he", "she", "someone", "somebody"}
        or noun.lemma_.lower() in PERSON_NOUNS | _WITNESS_NOUNS | _MORE_PEOPLE
    )


def _is_stated(verb: Token) -> bool:
    if assess_factuality(verb).is_asserted:
        return True
    return _speaker(verb) is not None and assess_own_clause(verb).is_asserted


def _speaker(verb: Token) -> Token | None:
    """Who says so, if it is the person who saw it: "Paul says he saw the crash"."""
    if verb.dep_ != "ccomp" or verb.head.lemma_.lower() not in _SAYS:
        return None
    speaker, seer = subject(verb.head), subject(verb)
    if speaker is None or seer is None or seer.lower_ not in {"he", "she", "they"}:
        return None
    return speaker if assess_factuality(verb.head).is_asserted else None


def _perceives_event(verb: Token) -> bool:
    if any(t.lemma_.lower() in _NOT_IN_PERSON for c in verb.children if c.dep_ in {"prep", "advmod"}
           for t in c.subtree):
        return False
    return any(
        _is_event(c, verb) if c.dep_ == "dobj" else _is_happening(c, verb)
        for c in verb.children if c.dep_ in {"dobj", "ccomp"} or c.dep_ == "advcl" and c.tag_ == "VBG" and any(
            s.dep_ == "nsubj" and s.i > verb.i for s in c.children)  # "witnessed my boss screaming at me"
    )


def _is_event(noun: Token, verb: Token) -> bool:
    word, act = noun.lemma_.lower(), verb.lemma_.lower()
    if word in _EVENTS or noun.lower_ in _ALL_OF_IT:
        return True
    if word == "it":
        return act in _DIRECT_PERCEPTION or any(c.lower_ == "all" for c in (*noun.children, *verb.children))
    if word == "thing":
        return any(c.lower_ in {"whole", "entire"} for c in noun.children)
    if act == "hear":
        return word in _HEARD
    if act == "witness":
        return word not in _NOT_AN_EVENT
    # "A neighbour filmed him"
    return act in _RECORDS and (noun.lower_ in {"him", "her", "them", "me", "us"} or word in PERSON_NOUNS)


def _is_happening(clause: Token, verb: Token) -> bool:
    """ "him push me", "what happened"; not "that he was fired" or "it was compromised"."""
    if any(c.lower_ in {"what", "how"} for c in clause.children):
        return clause.lemma_ != "be"
    if clause.pos_ != "VERB" or any(
        c.dep_ == "mark" or c.dep_ in {"aux", "auxpass"} and c.tag_ in {"VBD", "VBZ", "VBP", "MD"}
        for c in clause.children
    ):
        return False
    who = subject(clause)
    if who is None or who.lower_ in {"i", "he", "she", "we", "they"}:
        return False
    passive = who.dep_ == "nsubjpass" or any(c.lemma_ in {"be", "get"} for c in clause.children if c.dep_ == "auxpass")
    return who.lower_ not in {"me", "us"} or passive or clause.lemma_.lower() in _BEFALLS
