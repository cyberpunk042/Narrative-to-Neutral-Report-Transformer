"""NLP — Semantic sensor layer."""

from ntnrt.nlp.interfaces import EntityExtractor, EventExtractor, SpanTagger
from ntnrt.nlp.spacy_loader import get_nlp, reset_nlp

__all__ = [
    # Interfaces
    "SpanTagger",
    "EntityExtractor",
    "EventExtractor",
    # Loader
    "get_nlp",
    "reset_nlp",
]

