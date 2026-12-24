"""
SpaCy Loader — Centralized NLP resource management.

Provides a single shared spaCy model instance across all passes.
This avoids loading the model multiple times and provides a single
point of configuration.
"""

from collections import OrderedDict
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    import spacy


class _RememberingLanguage:
    """
    A spaCy model that parses each text once.

    The passes ask for the same sentences again and again: about 7 parses in 10
    are repeats. The same Doc is handed out each time, so a caller must not change it.
    """

    def __init__(self, nlp: "spacy.language.Language", limit: int = 2048) -> None:
        self._nlp = nlp
        self._limit = limit
        self._docs: OrderedDict[str, Any] = OrderedDict()

    def __call__(self, text: str) -> "spacy.tokens.Doc":
        doc = self._docs.get(text)
        if doc is None:
            doc = self._nlp(text)
            self._docs[text] = doc
            if len(self._docs) > self._limit:
                self._docs.popitem(last=False)
        return doc

    def __getattr__(self, name: str) -> Any:
        return getattr(self._nlp, name)

    def forget(self) -> None:
        self._docs.clear()


# Lazy-loaded spaCy model
_nlp: _RememberingLanguage | None = None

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


def get_nlp(model_name: str = DEFAULT_MODEL) -> _RememberingLanguage:
    """
    Get or load the shared spaCy model.

    This function lazy-loads the spaCy model on first call and
    returns the cached instance on subsequent calls.

    Args:
        model_name: The spaCy model to load (default: en_core_web_sm)

    Returns:
        The loaded spaCy model, which remembers the texts it has parsed

    Raises:
        RuntimeError: If the model cannot be loaded
    """
    global _nlp

    if _nlp is None:
        try:
            _nlp = _RememberingLanguage(_load(model_name))
        except OSError:
            raise RuntimeError(
                f"spaCy model '{model_name}' not found. "
                f"Install with: python -m spacy download {model_name}"
            )

    return _nlp


def forget_parses() -> None:
    """Drop the remembered parses, so that no narrative stays in memory after its report."""
    if _nlp is not None:
        _nlp.forget()


def reset_nlp() -> None:
    """
    Reset the cached NLP model.

    Useful for testing or changing models at runtime.
    """
    global _nlp
    _nlp = None
