"""
Which language is a text in? NTNRT reads English only.

It does not notice by itself: Spanish "me robó la cartera" (they stole my wallet)
came out as "Reporter robó la cartera" (the reporter stole the wallet).

Two uses:

- The Engine asks whether a whole narrative can be read (`can_read`).
- `find_foreign` finds single sentences in another language. They are kept word for
  word and not analyzed: ntnrt/passes/other_language.py. A clean report leaves them out.

The guess comes from py3langid, a small statistical model that works offline. It is
unsure about short texts and about texts full of names, and now and then it is wrong:
it takes "The door was open." for Dutch. So only a sure guess counts, and not if most
of the words are English.
Why this tool, and how it was measured: docs/milestones/engine_milestone_2.md, 5.2.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache
from typing import Any

from spacy.lang.en.stop_words import STOP_WORDS

from ntnrt.nlp.proper_names import is_english
from ntnrt.nlp.quotes import find_quotes, straighten_quotes

SURE = 0.5
VERY_SURE = 0.9
MOSTLY = 0.6  # Share of English words that outweighs a sure guess, but not a very sure one
MIN_WORDS = 3  # Fewer say too little: "Officer Tremblay."

_ENGLISH = {"en", "pcm"}  # pcm: Nigerian Pidgin, the guess for some informal English
_NO_LANGUAGE = "zxx"
_NAMES = {
    "ar": "Arabic", "bn": "Bengali", "de": "German", "el": "Greek", "es": "Spanish", "fa": "Persian",
    "fr": "French", "he": "Hebrew", "hi": "Hindi", "ht": "Haitian Creole", "it": "Italian", "ja": "Japanese",
    "ko": "Korean", "la": "Latin", "nl": "Dutch", "pa": "Punjabi", "pl": "Polish", "pt": "Portuguese",
    "ro": "Romanian", "ru": "Russian", "so": "Somali", "sw": "Swahili", "tl": "Tagalog", "tr": "Turkish",
    "uk": "Ukrainian", "ur": "Urdu", "vi": "Vietnamese", "zh": "Chinese",
}

_SENTENCE = re.compile(r"[^.!?。！？؟\n]*(?:[.!?](?!\s)[^.!?。！？؟\n]*)*[.!?。！？؟]*")
_WORD = re.compile(r"[^\W\d_]+")
# Written without spaces between words: every letter counts as one
_NO_SPACES = re.compile(r"[\u0e00-\u0eff\u1000-\u109f\u1780-\u17ff\u3040-\u30ff\u3400-\u9fff]")


@dataclass(frozen=True)
class Guess:
    """The most likely language of a text."""

    code: str
    probability: float
    english_words: float = 0.0  # Share of the words

    @property
    def english(self) -> bool:
        return self.code in _ENGLISH

    @property
    def foreign(self) -> bool:
        """Surely another language."""
        if self.english or self.code == _NO_LANGUAGE:
            return False
        return self.probability >= (VERY_SURE if self.english_words >= MOSTLY else SURE)

    @property
    def name(self) -> str:
        """For people: "Spanish"."""
        return _NAMES.get(self.code, f"another language (code '{self.code}')")


@dataclass(frozen=True)
class Foreign:
    """A sentence in another language."""

    start: int
    end: int
    language: str


@lru_cache(maxsize=1)
def _model() -> Any:
    from py3langid.langid import MODEL_FILE, LanguageIdentifier
    return LanguageIdentifier.from_model_file(MODEL_FILE, norm_probs=True)


def guess(text: str) -> Guess:
    """The most likely language of ``text``."""
    letters = [c for c in text if c.isalpha()]
    if not letters:
        return Guess(_NO_LANGUAGE, 1.0)
    if sum(c.isupper() for c in letters) > len(letters) / 2:
        text = text.lower()  # The model knows few texts in capitals
    code, probability = _model().classify(text)
    words = _WORD.findall(text.lower())
    return Guess(str(code), float(probability), sum(_is_english(w) for w in words) / len(words))


def _is_english(word: str) -> bool:
    # The word list also holds "el" and "la"
    return word in STOP_WORDS if len(word) <= 2 else is_english(word)


def find_foreign(text: str) -> list[Foreign]:
    """
    The sentences of ``text`` that are surely in another language.

    Quoted words do not count: a quote is kept as it is anyway.
    """
    guesses = [(start, end, guess(own)) for start, end, own in _sentences(text)]
    # Beside a sentence that is surely Spanish, a likely Spanish one is Spanish too
    present = {g.code for _, _, g in guesses if g.foreign}
    return [Foreign(start, end, g.name) for start, end, g in guesses if g.foreign or g.code in present]


def can_read(text: str) -> Guess | None:
    """None if ``text`` can be read, or the language it is mostly written in."""
    whole = guess(_without_quotes(text))
    foreign = find_foreign(text)
    if not whole.foreign and not foreign:
        return None
    ranges = {(f.start, f.end) for f in foreign}
    english = other = 0
    for start, end, own in _sentences(text):
        size = sum(c.isalpha() for c in own)
        if (start, end) in ranges:
            other += size
        elif guess(own).english:
            english += size
    if english > other:
        return None
    if whole.foreign:
        return whole
    longest = max(foreign, key=lambda f: f.end - f.start)
    return guess(text[longest.start : longest.end])


def blank(text: str, foreign: list[Foreign]) -> str:
    """``text`` with spaces in place of these sentences: every position stays the same."""
    for f in foreign:
        text = text[: f.start] + " " * (f.end - f.start) + text[f.end :]
    return text


def _sentences(text: str) -> list[tuple[int, int, str]]:
    """Start, end and own words of each sentence that is long enough to tell."""
    own = _without_quotes(text)
    found = []
    for match in _SENTENCE.finditer(own):
        words = match.group()
        if len(_WORD.findall(words)) >= MIN_WORDS or len(_NO_SPACES.findall(words)) >= MIN_WORDS:
            start = match.start() + len(words) - len(words.lstrip())
            end = match.end() - (len(words) - len(words.rstrip()))
            found.append((start, end, words))
    return found


def _without_quotes(text: str) -> str:
    straight = straighten_quotes(text)
    for start, end in find_quotes(straight if len(straight) == len(text) else text):
        text = text[:start] + " " * (end - start) + text[end:]
    return text
