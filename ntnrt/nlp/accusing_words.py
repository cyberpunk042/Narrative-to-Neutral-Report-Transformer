"""
Words that accuse somebody: "swindled", "embezzlement", "impostor", "vile".

The word lists come from WordNet (see ``data/accusations.txt``). Whether a word
accuses anyone in its sentence is decided by ``ntnrt.nlp.claims``.
"""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import TYPE_CHECKING

from ntnrt.nlp.phrases import direct_object
from ntnrt.nlp.spacy_loader import get_nlp
from ntnrt.nlp.voice import passive_agent, passive_auxiliaries

if TYPE_CHECKING:
    from spacy.tokens import Doc, Token

_PARTS_OF_SPEECH = {
    "verb": {"VERB"},
    "act": {"NOUN", "PROPN"},
    "person": {"NOUN", "PROPN"},
    "quality": {"ADJ"},
    "manner": {"ADV"},
}
_VOWELS = "aeiou"
_WORD = re.compile(r"\w+")
# Not in the lists, or only among the weaker words
_ALSO_STRONG = re.compile(r"\b(?:forged|forging|fake|untrue|violations?(?= of\b))\b", re.IGNORECASE)
_LONG_ENOUGH = 6  # Shorter words have too many neighbours


def find_accusing_words(text: str, kind: str) -> list[tuple[int, int]]:
    """
    Where ``text`` uses an accusing word of one kind.

    Args:
        kind: "verb", "act", "person", "quality" or "manner"; "check-verb" and so on
            for weaker words
    """
    candidates = _spans(kind, text)
    if not candidates:
        return []
    doc = _parse(text)
    return [(start, end) for start, end in candidates if _is_used_as(doc, start, end, kind)]


def find_strong_words(text: str) -> list[tuple[int, int, str]]:
    """Every word of the stronger lists, however it is used, as (start, end, kind)."""
    found = [(*span, kind) for kind in _PARTS_OF_SPEECH for span in _spans(kind, text)]
    return found + [(*match.span(), "quality") for match in _ALSO_STRONG.finditer(text)]


def find_misspelled(text: str) -> list[tuple[int, int]]:
    """
    Words one letter away from a strong accusing word: "dishonnest", "corrrupt".

    Only words that are no English words: "flight" is not a wrong "fight".
    """
    doc = _parse(text)
    return [
        (token.idx, token.idx + len(token))
        for token in doc
        if len(token) >= _LONG_ENOUGH and token.is_alpha and token.is_ascii
        and (token.is_lower or token.is_upper or token.is_sent_start)
        and not {token.lower_, token.lemma_.lower()} & _known_words()
        and any(near[0] == token.lower_[0] and near in _single_words() for near in _one_letter_off(token.lower_))
    ]


def is_accusing(word: str, kind: str) -> bool:
    return _pattern(kind).fullmatch(word) is not None


def without_person_labels(text: str) -> str:
    """"The con men left" -> "The individuals left"."""
    singular = _words()["person"]

    def neutral(match: re.Match[str]) -> str:
        label = match.group()
        if label[0].isupper():
            return label  # A name: "Officer Crook"
        return "individual" if label in singular else "individuals"

    return _pattern("person").sub(neutral, text)


@lru_cache(maxsize=1)
def _words() -> dict[str, list[str]]:
    lines = (Path(__file__).parent / "data" / "accusations.txt").read_text(encoding="utf-8").splitlines()
    kinds: dict[str, list[str]] = {}
    for line in lines:
        if line.startswith("["):
            current = kinds.setdefault(line.strip("[]"), [])
        elif line and not line.startswith("#"):
            current.append(line)
    return kinds


@lru_cache(maxsize=1)
def _known_words() -> frozenset[str]:
    """
    The words that come with the language model.

    Read from its file: the list in memory grows with every text, misspellings included.
    """
    words = json.loads((get_nlp().path / "vocab" / "strings.json").read_text(encoding="utf-8"))
    return frozenset(word.lower() for word in words if len(word) > 2 and word.isalpha())


@lru_cache(maxsize=1)
def _single_words() -> frozenset[str]:
    """The strong accusing words in all their forms."""
    words = _words()
    forms = {form for verb in words["verb"] if " " not in verb for form in verb_forms(verb)}
    forms |= {"false", "forged"}
    return frozenset(forms | {w for kind in ("act", "person", "quality", "manner") for w in words[kind] if " " not in w})


def _one_letter_off(word: str) -> set[str]:
    """One letter added, left out, changed, or two letters swapped."""
    parts = [(word[:i], word[i:]) for i in range(len(word) + 1)]
    letters = "abcdefghijklmnopqrstuvwxyz"
    return (
        {a + b[1:] for a, b in parts if b}
        | {a + b[1] + b[0] + b[2:] for a, b in parts if len(b) > 1}
        | {a + c + b[1:] for a, b in parts if b for c in letters}
        | {a + c + b for a, b in parts for c in letters}
    )


@lru_cache(maxsize=16)
def _forms(kind: str) -> frozenset[str]:
    forms: set[str] = set()
    words = _words()[kind]
    kind = kind.removeprefix("check-")
    for word in words:
        first, _, rest = word.partition(" ")
        rest = f" {rest}" if rest else ""
        if kind == "verb":
            forms |= {form + rest for form in verb_forms(first)}
        elif kind in {"act", "person"}:
            forms |= {word, _plural(word)}
            if kind == "act":  # "The bullying went on for months"
                gerunds = (f for v in _words()["verb"] if " " not in v for f in verb_forms(v))
                forms |= {f for f in gerunds if f.endswith("ing")}
        else:
            forms.add(word)
    forms |= {form.replace(right, wrong) for form in forms for right, wrong in _MISSPELLED if right in form}
    return frozenset(forms)


@lru_cache(maxsize=16)
def _first_words(kind: str) -> frozenset[str]:
    return frozenset(match[0].lower() for form in _forms(kind) if (match := _WORD.match(form)))


def _spans(kind: str, text: str) -> list[tuple[int, int]]:
    """Where the words of one list stand. The long pattern runs only if it can match."""
    if _first_words(kind).isdisjoint(_WORD.findall(text.lower())):
        return []
    return [match.span() for match in _pattern(kind).finditer(text)]


@lru_cache(maxsize=16)
def _pattern(kind: str) -> re.Pattern[str]:
    escaped = (re.escape(f) for f in sorted(_forms(kind), key=len, reverse=True))
    whole = "|".join(escaped).replace("someone's", r"(?:my|our|his|her|their|your|\w+['’]s)").replace(
        "one's", r"(?:my|our|his|her|their|your|\w+['’]s)"
    )
    return re.compile(rf"\b(?:{whole})\b", re.IGNORECASE)


# As written in real complaints
_MISSPELLED = (
    ("harass", "harras"), ("harass", "harrass"), ("harass", "haras"), ("fraudulent", "fraudulant"),
    ("fraudulent", "fradulent"), ("fraudulent", "fraudelent"), ("fraudulent", "fraudlent"),
    ("deceiv", "deciev"), ("thief", "theif"), ("illegal", "ilegal"), ("discriminat", "descriminat"),
    ("mislead", "misslead"), ("manipulat", "manuplat"),
)


_IRREGULAR = {
    "steal": {"stole", "stolen", "stealing", "steals"},
    "mislead": {"misled", "misleading", "misleads"},
    "hide": {"hid", "hidden", "hiding", "hides"},
    "lead": {"led", "leading", "leads"},
    "forbear": {"forbore"},
    "put": {"put", "putting", "puts"},
    "overcome": {"overcame"},
    "gaslight": {"gaslit", "gaslighting", "gaslights", "gaslighted"},
}


def verb_forms(verb: str) -> set[str]:
    if verb in _IRREGULAR:
        return {verb} | _IRREGULAR[verb]
    if verb.endswith("e"):
        return {verb, f"{verb}s", f"{verb}d", f"{verb[:-1]}ing"}
    if verb.endswith("y") and verb[-2] not in _VOWELS:
        return {verb, f"{verb[:-1]}ies", f"{verb[:-1]}ied", f"{verb}ing"}
    forms = {verb, f"{verb}s", f"{verb}es", f"{verb}ed", f"{verb}ing"}
    if verb[-1] not in _VOWELS + "wxy" and verb[-2] in _VOWELS:  # "conned", "kidnapped"
        forms |= {f"{verb}{verb[-1]}ed", f"{verb}{verb[-1]}ing"}
    return forms


def _plural(noun: str) -> str:
    if noun.endswith("man"):
        return f"{noun[:-3]}men"
    if noun.endswith("thief"):
        return f"{noun[:-1]}ves"
    if noun.endswith("y") and noun[-2] not in _VOWELS:
        return f"{noun[:-1]}ies"
    return f"{noun}es" if noun.endswith(("s", "x", "ch", "sh")) else f"{noun}s"


@lru_cache(maxsize=64)
def _parse(text: str) -> Doc:
    return get_nlp()(text)


def _is_used_as(doc: Doc, start: int, end: int, kind: str) -> bool:
    span = doc.char_span(start, end, alignment_mode="expand")
    if span is None or not len(span):
        return False
    if len(span) > 1:
        return True  # "pulled the wool over my eyes" has one meaning
    kind = kind.removeprefix("check-")
    token: Token = span.root
    if kind == "quality" and token.pos_ == "VERB":  # "What he did was misleading"
        return token.dep_ in {"acomp", "amod"}
    if kind == "verb" and token.pos_ == "ADJ" and token.dep_ == "amod" and token.lower_.endswith("ed"):
        return True  # "a falsified debt"
    if kind == "act" and token.dep_ == "acomp":  # "It was cruelty", read as an adjective
        return True
    if kind == "verb" and token.lemma_ == "stalk" and not passive_auxiliaries(token):
        return direct_object(token) is not None  # not "He stalked off"
    if kind == "verb" and passive_agent(token) is not None:  # "humiliated by him", read as an adjective
        return True
    return token.pos_ in _PARTS_OF_SPEECH[kind]
