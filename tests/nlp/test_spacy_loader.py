"""The model parses a text once per report, and keeps nothing afterwards."""

from ntnrt.core.context import TransformRequest
from ntnrt.core.engine import Engine
from ntnrt.nlp import spacy_loader
from ntnrt.pipelines import setup_default_pipeline


def test_a_text_is_parsed_once():
    nlp = spacy_loader.get_nlp()
    assert nlp("The door was open.") is nlp("The door was open.")


def test_the_oldest_parse_makes_room():
    small = spacy_loader._RememberingLanguage(str.upper, limit=2)
    for text in ("a", "b", "c"):
        small(text)
    assert list(small._docs) == ["b", "c"]


def test_no_narrative_stays_in_memory():
    engine = Engine()
    setup_default_pipeline(engine)
    for clean in (False, True):
        engine.transform(TransformRequest(text="I called the bank.", clean_report=clean), "default")
        assert not spacy_loader.get_nlp()._docs
