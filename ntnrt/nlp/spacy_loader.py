"""
SpaCy Loader — Centralized NLP resource management.

Provides a single shared spaCy model instance across all passes.
This avoids loading the model multiple times and provides a single
point of configuration.
"""

import re
import sys
import threading
from collections import OrderedDict
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    import spacy


# The parses of the report being made. Each report has its own, also when several
# are made at the same moment, so none can empty or read another's.
_parses: ContextVar[OrderedDict[str, Any] | None] = ContextVar("ntnrt_parses", default=None)
# The ones without entities are kept apart, so that nobody gets one by mistake
_parts: ContextVar[dict[str, Any] | None] = ContextVar("ntnrt_parses_without_entities", default=None)


def text_of(doc: "spacy.tokens.Doc") -> str:
    """``doc.text``. spaCy puts it together again on every use, which takes long for a long text."""
    text = doc.user_data.get("text")
    if text is None:
        text = doc.user_data["text"] = doc.text
    return str(text)


@contextmanager
def remember_parses() -> Iterator[OrderedDict[str, Any]]:
    """Parse each text once inside this block, and keep no narrative after it."""
    parses: OrderedDict[str, Any] = OrderedDict()
    token, other_token = _parses.set(parses), _parts.set({})
    try:
        yield parses
    finally:
        _parses.reset(token)
        _parts.reset(other_token)


class _RememberingLanguage:
    """
    A spaCy model that parses each text once per report (see ``remember_parses``).

    The passes ask for the same sentences again and again: about 7 parses in 10
    are repeats. The same Doc is handed out each time, so a caller must not change it.
    """

    def __init__(self, nlp: "spacy.language.Language", limit: int = 2048) -> None:
        self._nlp = nlp
        self._limit = limit

    def __call__(self, text: str) -> "spacy.tokens.Doc":
        parses = _parses.get()
        if parses is None:
            return self._nlp(text)
        doc = parses.get(text)
        if doc is None:
            doc = parses[text] = self._nlp(text)
            if len(parses) > self._limit:
                parses.popitem(last=False)
        return doc

    def read_ahead(self, texts: Iterable[str]) -> None:
        """
        Parse these texts together, for the calls that follow.

        The parses are the same as one by one, in less than half the time: most of the
        time of a short text goes into starting the model.
        """
        parses = _parses.get()
        if parses is None:
            return
        new = [text for text in dict.fromkeys(texts) if text not in parses]
        if len(new) < 2 or len(new) + len(parses) > self._limit:
            return
        parses.update(zip(new, self._nlp.pipe(new, batch_size=64), strict=True))

    def without_entities(self, text: str) -> "spacy.tokens.Doc":
        """The same parse without ``ents``, in about two thirds of the time."""
        parses = _parses.get()
        parts = _parts.get()
        doc: spacy.tokens.Doc | None = None
        for known in (parses, parts):
            if doc is None and known is not None:
                doc = known.get(text)
        if doc is None:
            doc = self._nlp(text, disable=["ner"])
            if parts is not None:
                parts[text] = doc
        return doc

    def __getattr__(self, name: str) -> Any:
        return getattr(self._nlp, name)


# Lazy-loaded spaCy model
_nlp: _RememberingLanguage | None = None

# spaCy's caches rely on Python's lock. Where Python runs without it, each thread has its own model
_own = threading.local()
_loading = threading.Lock()


def _without_lock() -> bool:
    """Do threads really run at the same moment? Only sure once spaCy is loaded: that can turn the lock on."""
    import spacy  # noqa: F401
    return not getattr(sys, "_is_gil_enabled", lambda: True)()

# Default model name
DEFAULT_MODEL = "en_core_web_sm"

# The model knows "Dr." and "Mr.", but ends the sentence after "Det."
_RANKS = ("Det", "Sgt", "Lt", "Capt", "Cpl", "Ofc", "Insp", "Cmdr", "Supt", "Dep")


def _load(model_name: str) -> Any:
    import spacy
    nlp: Any = spacy.load(model_name)
    for rank in _RANKS:
        for written in (rank, rank.upper()):
            nlp.tokenizer.add_special_case(f"{written}.", [{"ORTH": f"{written}."}])
    for word in ("rear-ended", "rear-ending"):  # One verb, not "ended"
        nlp.tokenizer.add_special_case(word, [{"ORTH": word}])
    nlp.get_pipe("attribute_ruler").add(  # "I was rear-ended by a van"
        patterns=[[{"LOWER": {"IN": ["was", "were", "got"]}}, {"LOWER": "rear-ended"}]],
        attrs={"TAG": "VBN", "POS": "VERB"}, index=1,
    )
    return nlp


_BADGE = re.compile(r"\b(?:badge|shield)\s?(?:#|no\.?\s?#?)\s?(?=\d)", re.IGNORECASE)


def spell_out_badges(text: str) -> str:
    """
    "Officer Marsh, badge #4471, hit me" with "number" for "badge #". Every position stays the same.

    The parser takes "badge #" for a verb, and then finds no other act in the sentence.
    """
    return _BADGE.sub(lambda m: "number".ljust(len(m.group())), text)


def get_nlp(model_name: str = DEFAULT_MODEL) -> _RememberingLanguage:
    """
    Get or load the shared spaCy model.

    This function lazy-loads the spaCy model on first call and
    returns the cached instance on subsequent calls. On a free-threaded
    Python without its lock, each thread gets an instance of its own.

    Args:
        model_name: The spaCy model to load (default: en_core_web_sm)

    Returns:
        The loaded spaCy model, which remembers the texts it has parsed

    Raises:
        RuntimeError: If the model cannot be loaded
    """
    global _nlp

    if _nlp is not None:
        return _nlp
    mine: _RememberingLanguage | None = getattr(_own, "nlp", None)
    if mine is not None:
        return mine
    with _loading:
        if _nlp is not None:  # Another thread was first
            return _nlp
        try:
            nlp = _RememberingLanguage(_load(model_name))
        except OSError:
            raise RuntimeError(
                f"The language model '{model_name}' is missing, so no narrative can be read. "
                f"Install it with: python -m spacy download {model_name}"
            )
        if _without_lock():
            _own.nlp = nlp
        else:
            _nlp = nlp
    return nlp


def reset_nlp() -> None:
    """
    Reset the cached NLP model.

    Useful for testing or changing models at runtime.
    """
    global _nlp
    _nlp = None
    _own.nlp = None
