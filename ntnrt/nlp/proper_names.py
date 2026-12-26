"""
Is this capitalized word a person?

Used by the clean report. The language model alone misses about a quarter of the
names it has not seen, so the question is turned around: a capitalized word is a
person unless something shows that it is a place, a company or an ordinary word.

What stays although it could be a name is ``UNSURE``, and the report lists it.
"""

from __future__ import annotations

import re
from bisect import bisect_right
from enum import Enum
from functools import lru_cache
from pathlib import Path
from typing import TYPE_CHECKING

from ntnrt.nlp.referents import FEMALE_FIRST_NAMES, MALE_FIRST_NAMES
from ntnrt.nlp.relations import LOWER, RELATIONS, UPPER
from ntnrt.nlp.spacy_loader import get_nlp, text_of

if TYPE_CHECKING:
    from spacy.tokens import Doc, Token


class Verdict(Enum):
    PERSON = "person"
    OTHER = "other"      # A place, a company or an ordinary word
    UNSURE = "unsure"    # Kept, but a reader should look at it


def _read(name: str) -> frozenset[str]:
    lines = (Path(__file__).parent / "data" / f"{name}.txt").read_text(encoding="utf-8").splitlines()
    return frozenset(line for line in lines if line and not line.startswith("#"))


FIRST_NAMES = _read("first_names") | MALE_FIRST_NAMES | FEMALE_FIRST_NAMES
SURNAMES = _read("surnames")
_PLACES = _read("places")
_NOT_PEOPLE = _read("not_people")

_OFTEN_CAPITALIZED = FIRST_NAMES | SURNAMES | _PLACES | _NOT_PEOPLE

_DETERMINERS = {
    "the", "a", "an", "this", "that", "these", "those", "every", "each", "some", "any", "no",
    "my", "his", "her", "their", "our", "your", "its", "'s", "’s",
}
# Those of the list above where somebody can work or shop
_COMPANIES = frozenset(
    "adidas airbnb aldi amazon amtrak apple asda chipotle comcast costco cvs dhl domino's dunkin ebay facebook fedex "
    "google greyhound gucci ikea instagram kroger lidl lyft mastercard mcdonald's mcdonalds microsoft netflix nike paypal "
    "pepsi safeway sainsbury's samsung starbucks subway target tesco tesla uber ups usps venmo verizon vodafone walgreens "
    "walmart wendy's zelle".split()
)
COLORS = {"black", "white"}  # Written with a capital for a name and for a group of people
_SAYS_WHAT_SOMEBODY_IS = {
    "am", "is", "are", "was", "were", "be", "been", "being", "m", "re", "s", "'s", "’s", "as", "look", "looks", "looked",
}
_FAMILY = {"family", "brothers", "sisters", "kids", "children", "couple", "residence", "household"}
_SEASONS = {"summer", "autumn"}
MONTHS = {"april", "may", "june", "august"}  # Also first names
_TIME_WORDS = {
    "in", "on", "since", "until", "till", "last", "next", "early", "late", "mid", "during", "of",
    "through", "before", "after", "every", "this", "that", "and", "or", "between", "around", "was", "is",
}

_DAYS = {"yesterday", "today", "tonight", "tomorrow"}
_PREFIXES = {"", "pre", "post", "non", "anti", "ex", "co", "re", "op", "mid", "semi"}
_INTERJECTIONS = {"hey", "yo", "hmm", "ugh", "whoa", "wow", "nope", "yep", "ok", "omg", "wtf", "gonna", "gotta"}

# "in Jordan" is a place; "to Jordan" depends on the verb
_INSIDE = {"in", "into", "through", "across", "around", "outside", "throughout", "within", "downtown"}
_DIRECTIONS = {"to", "from", "toward", "towards", "for", "near", "of", "at", "via"}
_TRAVEL = {
    "move", "go", "drive", "travel", "fly", "return", "relocate", "bus", "train", "flight", "road",
    "trip", "way", "ride", "commute", "head", "live", "born", "arrive", "miles", "mile", "route",
    "highway", "city", "town", "state", "come", "leave", "visit",
}
_LOCAL = {"officer", "cop", "police", "people", "man", "woman", "deputy", "guy", "native", "everyone", "be"}
_SETTLEMENT = {"city", "town", "state", "country", "village", "suburb", "place", "neighborhood"}

_INTRODUCES_A_PERSON = re.compile(
    rf"\b(?:{RELATIONS}|officer|sergeant|deputy|detective|lieutenant|captain|nurse|doctor|manager|"
    r"supervisor|driver|guard|witness|teacher|clerk|cashier|paramedic|carer|lawyer|therapist),? $",
    re.IGNORECASE,
)

HUMAN_ACTS = {
    "say", "tell", "ask", "yell", "shout", "scream", "laugh", "cry", "walk", "run", "step", "sit",
    "stand", "hit", "push", "grab", "kick", "punch", "hold", "pull", "throw", "smile", "nod", "come",
    "arrive", "leave", "drive", "see", "hear", "watch", "help", "apologize", "apologise", "threaten",
    "hug", "kiss", "slap", "touch", "hand", "whisper", "wave", "reply", "answer", "admit", "call",
    "pick", "open", "close", "look", "turn", "fall", "bring", "live", "know", "want", "think",
}
_AIMED_AT_HUMANS = {
    "yell", "shout", "scream", "laugh", "smile", "talk", "speak", "listen", "apologize", "say",
    "give", "hand", "point", "look", "explain", "lie", "introduce", "text", "write", "show",
}
_DONE_TO_HUMANS = {
    "tell", "ask", "push", "grab", "kick", "punch", "hit", "help", "arrest", "marry", "meet",
    "thank", "question", "handcuff", "text", "give", "send", "hear", "watch",
}


def judge(doc: Doc, start: int, end: int) -> Verdict:
    """What the capitalized word or words ``doc.text[start:end]`` name."""
    text = text_of(doc)
    name = text[start:end]
    words = [w.lower() for w in name.split()]
    owns_a_relative = re.match(rf"(?:['’]s (?:{RELATIONS})|, who)\b", text[end:], re.IGNORECASE)
    if len(words) == 1 and words[0] in _NOT_PEOPLE & FIRST_NAMES | _PLACES and (
        owns_a_relative or (words[0] in _NOT_PEOPLE and _acts_like_a_person(_token_at(doc, start)))
    ):
        return Verdict.PERSON  # "Christian's mother", but "I am a Christian"
    if name.lower() in _NOT_PEOPLE or words[0] in _NOT_PEOPLE - FIRST_NAMES or (
        len(words) > 1 and words[0] in _NOT_PEOPLE and is_english(words[-1]) and words[-1] not in FIRST_NAMES
    ):
        return Verdict.OTHER
    before = _word_before(text, start)
    after = re.match(r"\s+([\w'’]+)", text[end:])
    following = after.group(1).lower() if after else ""

    if re.match(rf" (?:is|was) (?:a|the)(?: \w+)? (?:{'|'.join(_SETTLEMENT)})\b", text[end:]):
        return Verdict.UNSURE if words[0] in FIRST_NAMES else Verdict.OTHER
    if name.isupper():  # "ID", but also "THEN HAROLD CAME"
        if words[0] not in FIRST_NAMES or is_english(words[0]):
            return Verdict.UNSURE if uses_many_capitals(doc) and len(name) > 3 else Verdict.OTHER
        return Verdict.PERSON
    if following in {"accent", "drawl", "dialect"}:
        return Verdict.OTHER  # "A Southern accent"
    if re.match(r" #?\d", text[end:]) or re.search(
        r"\b(?:intersection|corner|junction) of (?:[A-Z]\w+ (?:and|&) )?$", just_before(text, start)
    ):
        return Verdict.OTHER  # "Room 312", "the corner of Main and Oak"
    if name.lower() in MONTHS:
        return _judge_month(doc, start, end, before)
    if _is_determiner(doc, start, before) and not re.match(r"['’]s\b", text[end:]):
        if following in _FAMILY:
            return Verdict.PERSON
        ordinary = all(is_english(w) for w in words) and not set(words) & FIRST_NAMES
        return Verdict.OTHER if ordinary else Verdict.UNSURE
    if _INTRODUCES_A_PERSON.search(just_before(text, start)) and not (words[0] in _PLACES and before in _DIRECTIONS):
        return Verdict.PERSON  # "The sergeant, Williams, came"
    if len(words) > 1:
        return _judge_phrase(doc, start, end, words, before)
    if starts_sentence(text, start) and is_english(words[0]):
        return _judge_first_word(doc, start, end)
    return _judge_word(doc, start, end, before)


def _judge_phrase(doc: Doc, start: int, end: int, words: list[str], before: str) -> Verdict:
    phrase = " ".join(words)
    if phrase in _PLACES:
        return Verdict.OTHER
    if words[0] in FIRST_NAMES or _is_labelled_person(doc, start, end):
        return Verdict.PERSON
    if all(is_english(w) for w in words):  # "Human Resources"
        return Verdict.UNSURE if set(words) & SURNAMES else Verdict.OTHER
    if before in _INSIDE:
        return Verdict.UNSURE
    return Verdict.PERSON


def _judge_first_word(doc: Doc, start: int, end: int) -> Verdict:
    """"Rose handed me a rose": the capital says nothing, so the sentence has to."""
    word = text_of(doc)[start:end].lower()
    token = _token_at(doc, start)
    if word not in FIRST_NAMES and word not in SURNAMES:
        calls_out = re.match(r"[,!]", text_of(doc)[end:]) and token.pos_ == "PROPN" and not token.is_stop
        verb = verb_after(text_of(doc), end)
        speaks = verb is not None and verb.lemma_ in {"tell", "say", "ask"} and token.tag_ in {"NNP", "VB", "NN"}
        is_doubtful = (calls_out and not _is_command(text_of(doc), start)) or (speaks and not token.is_stop)
        return Verdict.UNSURE if is_doubtful else Verdict.OTHER
    if re.match(r"['’]s\b", text_of(doc)[end:]):
        return Verdict.PERSON if word in FIRST_NAMES else Verdict.UNSURE
    verb = verb_after(text_of(doc), end)
    if verb is not None:
        if word in _SEASONS and verb.lemma_ not in HUMAN_ACTS:
            return Verdict.UNSURE
        if word in FIRST_NAMES or verb.lemma_ in HUMAN_ACTS:
            return Verdict.PERSON
        return Verdict.OTHER
    if word not in FIRST_NAMES:
        return Verdict.OTHER
    rest = text_of(doc)[end:]
    if re.match(rf",? and (?:I|me|[{UPPER}][{LOWER}]+)\b|, (?:my|his|her|our|their|who|a|an|the)\b", rest):
        return Verdict.PERSON
    if _is_command(text_of(doc), start):
        return Verdict.OTHER
    if re.match(r"[,!]", rest) and re.search(r"[\"“]$", just_before(text_of(doc), start)) and token.pos_ in {"PROPN", "NOUN"}:
        return Verdict.PERSON  # "Joy, get back!" he shouted
    if re.match(r"[,!]", rest) and not token.is_stop:
        return Verdict.UNSURE  # "Rose, stop!"
    return Verdict.OTHER


def _judge_word(doc: Doc, start: int, end: int, before: str) -> Verdict:
    word = text_of(doc)[start:end].lower()
    token = _token_at(doc, start)
    known = word in FIRST_NAMES
    if word in _PLACES:
        if not known and re.search(r"\b[A-Z][\w ]+, $", text_of(doc)[:start]):
            return Verdict.OTHER  # "Austin, Texas"
        if _is_place_here(doc, token, before, end):
            return Verdict.UNSURE if known else Verdict.OTHER
        return Verdict.PERSON if known or _acts_like_a_person(token) else Verdict.UNSURE
    if known:
        if is_english(word) and uses_many_capitals(doc):
            return Verdict.UNSURE
        return Verdict.PERSON
    if is_english(word):
        if uses_many_capitals(doc):
            return Verdict.OTHER
        if before == "on":
            return Verdict.OTHER  # "on Main"
        if verb_after(text_of(doc), end) is not None or word in SURNAMES or _is_labelled_person(doc, start, end) or _acts_like_a_person(token):
            return Verdict.PERSON
        return Verdict.UNSURE
    # A word nobody knows
    if _is_place_here(doc, token, before, end):
        return Verdict.UNSURE
    if starts_sentence(text_of(doc), start) and not _looks_like_a_name(doc, start, end, token):
        return Verdict.UNSURE  # "Teh officer"
    return Verdict.PERSON


def _judge_month(doc: Doc, start: int, end: int, before: str) -> Verdict:
    """"I heard June scream" and "I paid in June"."""
    rest = text_of(doc)[end:]
    if before in _TIME_WORDS or re.search(r"\d(?:st|nd|rd|th)? $", just_before(text_of(doc), start)) or re.match(r",? \d", rest):
        return Verdict.OTHER
    if starts_sentence(text_of(doc), start):
        verb = verb_after(text_of(doc), end)
        is_owner = re.match(r"['’]s\b", rest)
        return Verdict.PERSON if is_owner or (verb is not None and verb.lemma_ in HUMAN_ACTS) else Verdict.OTHER
    if before in {"by", "to", "for", "from", "with", "at"}:
        governor = _token_at(doc, start).nbor(-1).head
        written_by = before == "by" and any(c.dep_ == "auxpass" for c in governor.children)
        meant = written_by or before == "with" or governor.lemma_ in _AIMED_AT_HUMANS
        return Verdict.PERSON if meant else Verdict.OTHER
    return Verdict.PERSON


def _is_determiner(doc: Doc, start: int, before: str) -> bool:
    if before in {"this", "that"}:  # "told me that Beatriz had left"
        return _token_at(doc, start).nbor(-1).tag_ == "DT"
    return before in _DETERMINERS


def _is_place_here(doc: Doc, token: Token, before: str, end: int) -> bool:
    rest = text_of(doc)[end:]
    if re.match(r"['’]s\b", rest):
        return False
    if before in _INSIDE:
        return True
    state = re.match(r", ([A-Z][a-z]+(?: [A-Z][a-z]+)?|[A-Z]{2})\b", rest)
    if state and before in _DIRECTIONS and (state[1].lower() in _PLACES or state[1].isupper()):
        return True
    if before in _DIRECTIONS and token.i > 1:
        governor = token.nbor(-1).head
        if any(c.dep_ == "dobj" for c in governor.children):
            return False  # "left a note for Ingrid"
        return governor.lemma_.lower() in _TRAVEL or (before == "from" and governor.lemma_.lower() in _LOCAL)
    return before in {"visit", "visited", "left", "leaving"} and token.lower_ not in FIRST_NAMES


def is_place_here(doc: Doc, start: int, end: int) -> bool:
    """"in Jordan", but not "with Jordan"."""
    return _is_place_here(doc, _token_at(doc, start), _word_before(text_of(doc), start), end)


def _acts_like_a_person(token: Token) -> bool:
    joined = [token.head] if token.dep_ == "conj" else [c for c in token.children if c.dep_ == "conj"]
    if any(t.lower_ in {"i", "me", "he", "him", "she", "her"} for t in joined):
        return True  # "Yolanda and me"
    if token.dep_ == "conj":
        token = token.head
    if token.dep_ == "nsubj" or token.head.dep_ == "conj":
        return token.head.lemma_ in HUMAN_ACTS
    if token.dep_ in {"dobj", "dative"}:
        return token.head.lemma_ in _DONE_TO_HUMANS
    if token.dep_ != "pobj":
        return False
    return token.head.lower_ == "with" or token.head.head.lemma_ in _AIMED_AT_HUMANS


def _looks_like_a_name(doc: Doc, start: int, end: int, token: Token) -> bool:
    alone = not re.match(r" [a-z]", text_of(doc)[end:])  # "Vete de aquí" is no name
    return (
        (token.pos_ == "PROPN" and alone) or _is_labelled_person(doc, start, end)
        or bool(re.match(r"['’]s\b|,|!| and ", text_of(doc)[end:])) or verb_after(text_of(doc), end) is not None
    )


# =============================================================================
# Reading the sentence
# =============================================================================

def is_company(name: str) -> bool:
    """A well-known company, from the list of names that are no people."""
    return name.lower() in _COMPANIES


def is_made_up(word: str) -> bool:
    """"HomeNest" and "TradeHaven" are companies: ordinary words glued together. "McDonald" and "DeShawn" are not."""
    parts = re.findall(r"[A-Z][a-z]+", word)
    return (
        len(parts) > 1 and "".join(parts) == word and word.lower() not in FIRST_NAMES | SURNAMES
        and all(len(p) > 2 and is_english(p.lower()) for p in parts)
    )


def is_place_name(word: str) -> bool:
    return word.lower() in _PLACES


def just_before(text: str, start: int) -> str:
    """
    The words that lead up to a place: enough to know a title or the word before it, but not where it stands.

    A search for something at the end of ``text[:start]`` would read a long text from its beginning.
    """
    return text[max(0, start - 200) : start]


def starts_sentence(text: str, start: int) -> bool:
    before = text[:start]
    words = before.rstrip()
    return not words or words[-1] in ".!?:\"“‘'" or "\n" in before[len(words):]


def judge_known(doc: Doc, start: int, end: int) -> Verdict:
    """
    Like `judge`, for a word that is also the name of somebody in this text.

    After "Officer Marsh", "Marsh is rude" is about the officer; "Marsh gas" is not.
    UNSURE means that the word should stay, but that the reader should know.
    """
    verdict = judge(doc, start, end)
    word = text_of(doc)[start:end]
    if verdict is Verdict.UNSURE and not is_place_name(word):
        return Verdict.PERSON
    if verdict is not Verdict.OTHER or " " in word or word.lower() in MONTHS:
        return verdict
    first = starts_sentence(text_of(doc), start)
    before = _word_before(text_of(doc), start)
    rest = text_of(doc)[end:]
    if not first and (word.lower() not in COLORS or _is_determiner(doc, start, before)):
        return verdict
    if re.match(r",? and (?:I|me)\b|['’]s\b", rest):
        return Verdict.PERSON
    if first and (other := re.match(r" and ([A-Z][\w'’-]+)", rest)) and (
        not is_english(other[1].lower()) or other[1].lower() in FIRST_NAMES | SURNAMES
    ):
        return Verdict.PERSON  # "Moss and Kowalski are liars"
    if first and re.match(r"\s*[—–]\s*(?:an?|the|who|my|his|her|their)\b", rest):
        return Verdict.PERSON  # "Steep — a portly man — came in"
    if before in _SAYS_WHAT_SOMEBODY_IS and not first:
        return Verdict.UNSURE  # "He is Black"
    if first and re.match(r"[,!]", rest):
        return Verdict.UNSURE if _is_command(text_of(doc), start) else Verdict.PERSON  # "Cook, still angry, left"
    verb = verb_after(text_of(doc), end)
    if verb is not None:
        return Verdict.OTHER if verb.lower_ in {"are", "were"} else Verdict.PERSON  # "Banks were closed"
    return Verdict.OTHER if first or re.match(r" [a-z]+", rest) and not re.match(
        r" (?:to|and|or|on|in|at|for|with|by|from|about|again|who|because|when|while|before|after)\b", rest
    ) else Verdict.PERSON  # "young Black men", but "I told Black to stop"


def judge_like_a_place(doc: Doc, start: int, end: int) -> Verdict:
    """"Daniel Park" and "Madison Park": a first name, and a surname that is also a kind of place."""
    if text_of(doc)[start:end].split()[-1].lower() not in SURNAMES or _word_before(text_of(doc), start) in _INSIDE | {"the", "to", "of", "through"}:
        return Verdict.OTHER
    verb = verb_after(text_of(doc), end)
    if verb is not None and verb.lemma_ in HUMAN_ACTS:
        return Verdict.PERSON
    return Verdict.UNSURE if _is_labelled_person(doc, start, end) else Verdict.OTHER


def _word_before(text: str, start: int) -> str:
    match = re.search(r"([\w]+|['’]s) $", just_before(text, start))
    return match.group(1).lower() if match else ""


def _token_at(doc: Doc, start: int) -> Token:
    starts = doc.user_data.get("starts")
    if starts is None:
        starts = doc.user_data["starts"] = [t.idx for t in doc]
    last = bisect_right(starts, start)
    return next(t for t in doc[max(0, last - 1) : last] if start < t.idx + max(len(t.text), 1))


def may_be_a_name(text: str, start: int) -> bool:
    """"Musa Makhanya came", but not "Was Ingrid there?" or "Yesterday Olga came"."""
    sentence = re.split(r"(?<=[.!?\n])", text[start:], maxsplit=1)[0]
    first = _parse(sentence)[0]
    return first.pos_ == "PROPN" and not first.is_stop and first.lower_ not in _DAYS and not _is_command(text, start)


def _is_command(text: str, start: int) -> bool:
    """"Stay, please", "Wait!": without its capital it reads as a verb or an exclamation."""
    sentence = re.split(r"(?<=[.!?\n])", text[start:], maxsplit=1)[0]
    return _parse(sentence[:1].lower() + sentence[1:])[0].pos_ in {"VERB", "AUX", "INTJ", "ADV"}


def _is_labelled_person(doc: Doc, start: int, end: int) -> bool:
    return any(e.label_ == "PERSON" and e.start_char < end and start < e.end_char for e in doc.ents)


def verb_after(text: str, end: int) -> Token | None:
    """The verb this word is the subject of. "Rose left" becomes "He left" to find it."""
    rest = re.match(r" [^.!?\n]*", text[end:])
    if rest is None or re.match(r" (?:I|you|he|she|it|we|they|me|my)\b", rest.group()):
        return None
    for token in list(_parse(f"He{rest.group()}."))[1:4]:
        if token.tag_ in {"VBD", "VBZ", "MD"}:
            return token
        if token.pos_ != "ADV":
            return None
    return None


def _parse(sentence: str) -> Doc:
    return get_nlp().without_entities(sentence)


def uses_many_capitals(doc: Doc) -> bool:
    """A Text Written Like This: there a capital is no sign of a name."""
    if "many_capitals" not in doc.user_data:
        ordinary = [
            t for t in doc
            if t.is_alpha and len(t.text) > 2 and t.pos_ in {"NOUN", "VERB", "ADJ", "PROPN"}
            and is_english(t.lower_) and t.lower_ not in _OFTEN_CAPITALIZED
            and t.i > 0 and doc[t.i - 1].is_alpha  # Not the first word of a sentence
        ]
        capitals = sum(t.text[0].isupper() for t in ordinary)
        doc.user_data["many_capitals"] = (len(doc) > 3 and text_of(doc).isupper()) or (
            len(ordinary) > 5 and capitals / len(ordinary) > 0.4
        )
    many: bool = doc.user_data["many_capitals"]
    return many


@lru_cache(maxsize=1)
def _english_words() -> frozenset[str]:
    lookups = get_nlp().get_pipe("lemmatizer").lookups
    tables = [lookups.get_table(name) for name in ("lemma_index", "lemma_exc")]
    return frozenset(w for table in tables for words in table.values() for w in words)


@lru_cache(maxsize=4096)
def is_english(word: str) -> bool:
    """A common English word, as far as the lemmatizer's word lists know."""
    known = _english_words()
    word = re.sub(r"(?:n['’]t|['’](?:re|ll|ve|d|m|s))$", "", word)
    if "-" in word:
        return all(part in _PREFIXES or is_english(part) for part in word.split("-"))
    if word in _INTERJECTIONS:
        return True
    if word in known or get_nlp().vocab[word].is_stop:
        return True
    return any(
        word.endswith(ending) and word[: -len(ending)] + new in known
        for ending, new in (("s", ""), ("es", ""), ("ies", "y"), ("ed", ""), ("ed", "e"), ("ing", ""), ("ing", "e"), ("ly", ""))
        if len(word) > len(ending) + 2
    )
