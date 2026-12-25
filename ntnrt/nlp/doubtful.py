"""
Find judgments the narrative leaves as the narrator wrote them.

No word list is complete, and some judgments hang on no single word:

    The clerk concealed my papers.     a weaker word, often harmless elsewhere
    She did it to punish me.           why she did it
    He knew I was innocent.            what was in his mind
    They were in on it together.       a secret agreement

Rewriting these unasked would often be wrong, so they are listed for a person to
decide. Denials, admissions, questions and other people's words are not listed.

Last comes a look at every strong accusing word that is still neither reworded nor
listed ("I sent them evidence of fraud"), so that none passes in silence.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass, replace
from functools import lru_cache
from typing import TYPE_CHECKING

from ntnrt.nlp.accusing_words import (
    find_accusing_words,
    find_misspelled,
    find_strong_words,
    verb_forms,
)
from ntnrt.nlp.assertions import by_narrator, is_claimed
from ntnrt.nlp.claims import ATTRIBUTES_OFFENCE
from ntnrt.nlp.factuality import Factuality, assess_factuality, is_quoted
from ntnrt.nlp.spacy_loader import get_nlp
from ntnrt.nlp.voice import passive_agent, passive_auxiliaries, subject

if TYPE_CHECKING:
    from spacy.tokens import Doc, Token

    from ntnrt.nlp.accusation_table import Passage

ACCUSATION = "accusation or judgment"
MOTIVE = "motive or state of mind"
COLLUSION = "secret agreement"
OPINION = "Reporter's opinion"

# "I was raped" is what the narrator went through. "I was deceived" also says what
# somebody meant to do.
_DECEIT = {
    "deceive", "mislead", "trick", "scam", "cheat", "defraud", "manipulate", "bully", "coerce",
    "discriminate", "lie", "rip", "con", "swindle", "dupe", "exploit", "extort", "harass",
}
_HARMLESS_FALSE = {"alarm", "start", "positive", "negative", "hope", "tooth", "ceiling", "impression", "sense", "bottom"}
_KINDS = ("verb", "act", "person", "quality", "manner")
_WEAKER_KINDS = ("verb", "act", "person", "quality")
# "The fraud department", "an identity theft report": what it is called, not what somebody did
_NAMED_AFTER = {
    "department", "dept", "unit", "team", "division", "office", "officer", "service", "line", "hotline",
    "specialist", "investigator", "analyst", "representative", "affidavit", "report", "claim", "request", "form",
    "packet", "alert", "protection", "prevention", "monitoring", "investigation", "case", "victim", "act", "law",
    "statute", "charge", "trial", "insurance", "warning", "awareness", "detection", "policy", "complaint", "occurrence",
    "hold", "block", "freeze", "flag", "information",
}
_BY_NOBODY = {"identity theft", "identity fraud", "identify theft", "identify fraud"}  # The thief is unknown
_THINKS = {"think", "believe", "feel", "suspect", "guess", "assume"}
_LOOKS = {"seem", "appear", "look", "sound"}
_SAYS = {
    "say", "tell", "state", "claim", "allege", "write", "explain", "insist", "reply", "answer", "suggest", "advise",
    "inform", "demand", "ask", "think", "believe", "feel", "conclude", "accuse", "admit", "warn", "argue", "mention",
}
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
    ACCUSATION: re.compile(
        r"\b(?:without (?:my|our) (?:\w+ (?:or |and )?)?(?:permission|consent|authori[sz]ation|knowledge|approval|agreement)|"
        r"without (?:permission|consent|authori[sz]ation)|"
        r"(?:force|coerce|pressure|push)d (?:me|us) (?:to|into|out)|forced (?:me|us) (?:to|into|out)|"
        r"pressur(?:ed|ing) (?:me|us)|hindered|obstructed|"
        r"overstepp?(?:ed|ing|s) (?:its|their|his|her)|in bad faith|against the law|under false preten[sc]es|"
        r"(?:ripped|ripping|rips) (?:me |us |people |customers )?off|rip-?off|lied to|"
        r"in an (?:attempt|effort) to (?:harm|hurt|damage|ruin|destroy|scare|intimidate|punish)|"
        r"(?:pose|poses|posed|posing) as|"
        r"getting away with|get away with|got away with|held hostage|holding (?:my|our) \w+ hostage|"
        r"disregard(?:ed|ing|s)|no regard for|(?:tak(?:e|en|ing)|took) advantage of(?! (?:the|this|that|an?)\b)|broken? the law|breaking the law|(?:set|sets|setting) (?:me|us|him|her|them|you) up (?:to|for)|(?:swept|sweep|sweeps|sweeping) (?:it|this|that|them|the matter) under the rug|unlicensed|(?:without|lacking) (?:a |any )?(?:license|licence|permit|authorization|authorisation))\b",
        re.IGNORECASE,
    ),
    COLLUSION: re.compile(
        r"\b(?:in on (?:it|this|that)|in cahoots|in league|"
        r"(?<!hands )(?<!arms )(?<!wrists )behind (?:my|our|his|her|their) backs?|"
        r"looked the other way|turned a blind eye|protecting (?:each other|one another|their own))\b",
        re.IGNORECASE,
    ),
    MOTIVE: re.compile(
        r"\b(?:out to get|had it in for|has it in for|on purpose|willful(?:ly)?|wilful(?:ly)?|for no reason|just because|"
        r"didn['’]t care|did not care|couldn['’]t care less|took advantage of|taking advantage of)\b",
        re.IGNORECASE,
    ),
}

# An idiom accuses when its verb carries a particle and its object is the narrator.
# The word list alone cannot see these: "set me up", "pushed me around" hold no
# accusing word, yet the narrator states them as fact about somebody else. Only the
# verbs below are read this way, so "walked me out to the car" and "looked me up"
# stay as written. Each pairs with the particles that make it an idiom, not a manner.
_IDIOM_VERBS = {
    "set": {"up"},
    "push": {"around", "over"},
    "screw": {"over"},
    "sell": {"out"},
    "throw": {"under"},
    "hang": {"out"},
    "rip": {"off"},
    "lock": {"out"},
    "cut": {"loose", "out"},
}


@dataclass(frozen=True)
class Doubt:
    """A wording that may state a judgment as fact."""

    start: int
    end: int
    kind: str
    because: tuple[str, ...] = ()  # The words that counted, if the table of weights found it


def find_doubts(
    text: str, handled: Iterable[tuple[int, int]] = (), pointed_out: Iterable[Passage] = ()
) -> list[Doubt]:
    """
    Judgments the narrator states about someone else, in order.

    Args:
        handled: Spans the narrative already rewords or attributes
        pointed_out: Passages the table of weights found. They are listed unless a rule
            did so already, or the sentence shows that they accuse nobody
    """
    doc = get_nlp()(text)
    taken = []
    for start, end in handled:
        if start == end or text[start:end].strip().lower() == "a":  # "a fraud" -> "an alleged fraud"
            taken.append(_attributed_phrase(doc, end))
        else:
            taken.append((start, end))
    found: list[Doubt] = []

    def add(start: int, end: int, kind: str, because: tuple[str, ...] = ()) -> None:
        if not any(s < end and start < e for s, e in taken):
            taken.append((start, end))
            found.append(Doubt(start, end, kind, because))

    for kind, pattern in _PHRASES.items():
        for match in pattern.finditer(text):
            token = _token_at(doc, match.start(), match.end())
            if token is not None and (
                _is_about_others(token) or (kind is ACCUSATION and _is_left_open(token))
            ):
                add(*match.span(), kind)

    for token in doc:
        span = _mind_or_motive(token)
        if span is not None and _is_about_others(token):
            add(*span, MOTIVE)

    for token in doc:
        span = _idiom_against_me(token)
        if span is not None:
            add(*span, ACCUSATION)

    for prefix in ("check-", ""):
        for kind in _WEAKER_KINDS if prefix else _KINDS:
            for start, end in find_accusing_words(text, prefix + kind):
                token = _token_at(doc, start, end)
                if token is None or _is_narrators_own(token):
                    continue
                if _is_about_others(token) or _names_culprit_of_mine(token) or (prefix + kind != "check-verb" and _is_left_open(token)):
                    add(start, end, ACCUSATION)

    for start, end, kind in [*find_strong_words(text), *((*span, "misspelled") for span in find_misspelled(text))]:
        token = _token_at(doc, start, end)
        if token is not None and _passes_in_silence(token, kind, text[start:end].lower()):
            add(start, end, ACCUSATION)

    for passage in pointed_out:
        inside = doc.char_span(passage.start, passage.end, alignment_mode="expand")
        if inside is not None and not _accuses_nobody(next(filter(_is_accusing_word, inside), inside.root)):
            add(passage.start, passage.end, ACCUSATION, passage.because)

    for i, doubt in enumerate(found):
        judged = _token_at(doc, doubt.start, doubt.end)
        if doubt.kind == ACCUSATION and judged is not None and _is_opinion(judged):
            found[i] = replace(doubt, kind=OPINION)
    return sorted(found, key=lambda d: d.start)


def _attributed_phrase(doc: Doc, at: int) -> tuple[int, int]:
    """The phrase after an inserted "described as" or "alleged"."""
    token = next((t for t in doc if t.idx >= at), None)
    if token is None:
        return at, at
    while token.head.i > token.i and token.head.pos_ in {"NOUN", "PROPN", "ADJ"}:
        token = token.head
    last = token.right_edge
    return at, last.idx + len(last.text)


def _idiom_against_me(token: Token) -> tuple[int, int] | None:
    """
    "He set me up", "they pushed me around": an idiom verb, asserted by the narrator,
    with the narrator as its object. The whole verb-and-particle is listed.
    """
    if token.pos_ != "VERB" or token.dep_ != "ROOT" or token.lemma_.lower() not in _IDIOM_VERBS:
        return None
    if assess_factuality(token).value is not Factuality.ASSERTED or by_narrator(token):
        return None
    actor = subject(token)
    if actor is not None and actor.lower_ in {"i", "we"}:  # the narrator's own act
        return None
    object_ = next((c for c in token.children if c.dep_ == "dobj"), None)
    if object_ is None or not (object_.lower_ in _FIRST_PERSON or any(c.lower_ in _FIRST_PERSON for c in object_.children)):
        return None
    allowed = _IDIOM_VERBS[token.lemma_.lower()]
    particle = next(
        (c for c in token.children
         if (c.dep_ == "prt" or (c.dep_ == "advmod" and c.pos_ == "ADV") or c.dep_ == "oprd"
             or (c.dep_ == "prep" and c.lower_ in allowed))
         and c.lower_ in allowed),
        None,
    )
    if particle is None:
        return None
    return token.idx, particle.idx + len(particle.text)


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
        in_passing = token.dep_ == "relcl" and token.lemma_ not in _NEEDS_CLAUSE  # "the car he wanted"
        if (clause or token.lemma_ not in _NEEDS_CLAUSE) and not in_passing:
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
    agent = passive_agent(token)
    if agent is not None:
        return is_claimed(token) and agent.lower_ not in _FIRST_PERSON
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


@lru_cache(maxsize=1)
def _done_by_deceit() -> set[str]:
    """Matched by form: spaCy takes "scammed" for a form of "scamme"."""
    return {form for verb in _DECEIT for form in verb_forms(verb)}


def _goes_on(verb: Token) -> bool:
    """"I will not continue to be harassed by them": they do harass the narrator."""
    return (
        verb.dep_ == "xcomp" and verb.head.lemma_ in {"continue", "keep"} and passive_agent(verb) is not None
    )


def _is_left_open(token: Token) -> bool:
    """
    Said by the narrator about someone else, but not as a plain statement.

    "He threatened to illegally garnish my account", "I told them it was illegal",
    "I was deceived": too unclear to reword, and too much to pass over.
    """
    if is_quoted(token) or token.dep_ == "compound" or token.sent.text.rstrip().endswith("?"):
        return False
    verb = token
    while verb.pos_ not in {"VERB", "AUX"} and verb.head.i != verb.i:
        verb = verb.head
    if verb.pos_ not in {"VERB", "AUX"}:
        return True  # A sentence without a verb, or one the parser could not read
    if verb.dep_ in {"attr", "acomp", "oprd"} and verb.head.pos_ in {"VERB", "AUX"}:
        verb = verb.head  # "It was not kidnapping", "I felt betrayed"
    if _goes_on(verb) and by_narrator(verb.head):
        return verb.lower_ in _done_by_deceit()
    if passive_auxiliaries(verb):
        done_to = subject(verb)
        if done_to is not None and done_to.lower_ in _FIRST_PERSON:
            deceived = verb.lower_ in _done_by_deceit()
            return deceived and is_claimed(verb)
    elif by_narrator(verb) and verb is token:
        return False
    value = assess_factuality(verb).value
    if value is Factuality.ASSERTED:
        return not by_narrator(verb)
    if value not in {Factuality.UNREALIZED, Factuality.REPORTED}:
        return False

    speaker = verb  # Whose words, or whose plan?
    while speaker.dep_ not in {"ROOT", "relcl"} and speaker.head.i != speaker.i:
        speaker = speaker.head
        if speaker.pos_ in {"VERB", "AUX"} and assess_factuality(speaker).value is Factuality.DENIED:
            return False
    if value is Factuality.REPORTED:
        who = subject(speaker)
        return by_narrator(speaker) or (who is not None and who.lower_ == "it")  # "It is blatant..."
    whom = {c.lower_ for c in verb.head.children if c.dep_ in {"dobj", "nsubj", "dative"}}
    return not by_narrator(verb) and not whom & _FIRST_PERSON


def _passes_in_silence(token: Token, kind: str, word: str) -> bool:
    """Does this strong word accuse somebody, in a way no other rule recognizes?"""
    if is_quoted(token) or token.sent.text.rstrip().endswith("?") or word in _BY_NOBODY:
        return False
    if kind == "verb" and token.pos_ != "VERB" and (token.lower_ not in _done_by_deceit() or token.tag_ == "NNS"):
        return False  # "The wrong address", "a security breach", "cones"
    if kind == "person" and token.pos_ not in {"NOUN", "PROPN"}:
        return False  # "They hope to sneak in something"
    if kind not in {"quality", "manner"} and (token.dep_ in {"compound", "nmod"} or token.i + 1 < len(token.doc) and token.nbor().dep_ == "compound"):
        if token.head.lemma_.lower() in _NAMED_AFTER:
            return False
    above = list(token.ancestors)
    if any(t.lemma_ == "commit" and not by_narrator(t) and is_claimed(t) for t in above):
        return True  # "They have committed years of fraud"
    if _is_narrators_own(token) or any(t.lemma_ in {"accuse", "finding", "allegation", "suspicion"} for t in above):
        return False

    verb = token
    while verb.pos_ not in {"VERB", "AUX"} and verb.head.i != verb.i:
        verb = verb.head
    if verb.pos_ not in {"VERB", "AUX"}:
        return True
    states = verb.head if verb.dep_ in {"attr", "acomp", "oprd"} else verb
    is_said_of_doer = token is verb or token.dep_ in {"attr", "acomp", "oprd"} or token.head.dep_ == "attr"
    if is_said_of_doer and by_narrator(states):
        # "I defrauded them" and "I feel violated", but not "I have been misled"
        return token.lower_ in _done_by_deceit() and states.lemma_ == "be" and is_claimed(states)
    if token is verb and passive_auxiliaries(verb) and passive_agent(verb) is None:
        done_to = subject(verb)
        if done_to is not None and done_to.lower_ in _FIRST_PERSON and word not in _done_by_deceit():
            return False
    affected = subject(verb)
    if affected is not None and any(c.dep_ == "det" and c.lower_ == "no" for c in affected.children):
        return False  # "No money was stolen"
    if any(_is_said_by_others(t) for t in (verb, *verb.ancestors) if t is not token):
        return False
    if _is_opinion(token):
        return True
    if assess_factuality(states).value in {Factuality.DENIED, Factuality.HYPOTHETICAL}:
        if any(c.lower_ in {"should", "must"} for c in states.children) and token.dep_ in {"acomp", "attr"}:
            return True  # "This must be illegal"
        # "They may not use unfair means" is a rule. "I will dispute this illegal charge" is not
        return any(
            c.dep_ == "poss" or c.lower_ in {"the", "this", "that", "these", "those"}
            for noun in (token, *above) if noun.pos_ in {"NOUN", "PROPN"} for c in noun.children
        )
    return True


def _accuses_nobody(token: Token) -> bool:
    """
    A passage the table of weights found, but which states nothing about somebody else.

    "Not" alone proves nothing: "I did not agree to this" accuses. Only an accusing word
    can be denied: "There was no violation."
    """
    if is_quoted(token) or token.sent.text.rstrip().endswith("?"):
        return True
    if any(_is_said_by_others(t) for t in token.ancestors):
        return True
    if token.lemma_.lower() == "violation" and any(c.lower_ in {"parking", "traffic"} for c in token.children):
        return True
    verb = token
    while verb.pos_ not in {"VERB", "AUX"} and verb.head.i != verb.i:
        verb = verb.head
    actor = subject(verb)
    if actor is not None and actor.lower_ == "nobody":
        return True
    if not _is_accusing_word(token):
        return False
    if token.lower_ == "false" and token.head.lemma_ in _HARMLESS_FALSE:
        return True
    if token is verb and by_narrator(verb) and not passive_auxiliaries(verb):
        return True  # What the narrator did, or did not do
    if any(c.dep_ == "det" and c.lower_ == "no" for t in (token, *token.ancestors) for c in t.children):
        return True
    states = verb.head if verb.dep_ in {"attr", "acomp", "oprd"} else verb
    return any(c.dep_ == "neg" for t in (token, verb, states) for c in t.children) or (
        assess_factuality(verb).value is Factuality.DENIED
    )


def _is_accusing_word(token: Token) -> bool:
    if token.lower_ in _done_by_deceit():
        return True
    words = [(start, end) for start, end, _ in find_strong_words(token.doc.text)]
    for kind in _WEAKER_KINDS:
        words += find_accusing_words(token.doc.text, "check-" + kind)
    return any(start <= token.idx < end for start, end in words)


def _is_said_by_others(verb: Token) -> bool:
    who = subject(verb) if verb.lemma_ in _SAYS else None
    return who is not None and who.lower_ not in _FIRST_PERSON | {"it", "which", "this", "that"}


def _is_opinion(token: Token) -> bool:
    """"I feel this is unfair", "it seems like they are a scam"."""
    for verb in token.ancestors:
        if verb.lemma_ in _THINKS and by_narrator(verb) or verb.lemma_ in _LOOKS and verb.i < token.i:
            return True
        if verb.dep_ in {"conj", "relcl"} and verb.pos_ in {"VERB", "AUX"}:
            return False  # Another statement
    return False


def _names_culprit_of_mine(offence: Token) -> bool:
    return offence.dep_ == "pobj" and offence.head.head.lemma_ == "victim" and _names_culprit(offence)


def _names_culprit(offence: Token) -> bool:
    return any(c.dep_ == "poss" or (c.dep_ == "compound" and c.pos_ == "PROPN") for c in offence.subtree if c.i < offence.i)


def _is_narrators_own(token: Token) -> bool:
    """"My guilty conscience", "accused me of negligence", "a false alarm"."""
    if token.lower_ == "false" and token.dep_ == "amod" and token.head.lemma_ in _HARMLESS_FALSE:
        return True
    if any(c.dep_ == "poss" and c.lower_ in {"my", "our"} for c in token.children):
        return True
    if any(c.dep_ == "relcl" and _is_about_others(c) for c in token.children):
        return False  # "Please investigate the fraud that the bank committed"
    phrase = [c.lower_ for t in (token, token.head) for c in t.children if c.dep_ in {"det", "amod"}]
    if "no" in phrase or ("any" in phrase and not {"further", "more"} & set(phrase)):
        return True  # "any fraudulent charges", but not "any further retaliation"
    governor = token
    while governor.head.i != governor.i and governor.pos_ not in {"VERB", "AUX"}:
        governor = governor.head
        if governor.lemma_ == "victim" and _names_culprit(token):
            return False  # "a victim of the bank's scam"
        if governor.lower_ in {"no", "without"} or governor.lemma_ in {"victim", "survivor"}:
            return True
    return governor.lemma_ in ATTRIBUTES_OFFENCE
