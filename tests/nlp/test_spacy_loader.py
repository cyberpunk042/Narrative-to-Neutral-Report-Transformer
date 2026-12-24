"""The model parses a text once per report, and keeps nothing afterwards."""

import contextvars
from contextlib import contextmanager

from ntnrt.core.context import TransformRequest
from ntnrt.core.engine import Engine
from ntnrt.nlp import spacy_loader
from ntnrt.pipelines import setup_default_pipeline


def test_a_text_is_parsed_once():
    nlp = spacy_loader.get_nlp()
    with spacy_loader.remember_parses():
        assert nlp("The door was open.") is nlp("The door was open.")


def test_the_oldest_parse_makes_room():
    small = spacy_loader._RememberingLanguage(str.upper, limit=2)
    with spacy_loader.remember_parses() as parses:
        for text in ("a", "b", "c"):
            small(text)
        assert list(parses) == ["b", "c"]


def test_nothing_is_remembered_outside_a_report():
    nlp = spacy_loader.get_nlp()
    assert contextvars.Context().run(lambda: nlp("The door was open.") is not nlp("The door was open."))


def test_each_report_has_its_own_parses():
    nlp = spacy_loader.get_nlp()
    with spacy_loader.remember_parses() as outer:
        nlp("The door was open.")
        with spacy_loader.remember_parses() as inner:
            nlp("I called the bank.")
        assert list(outer) == ["The door was open."] and list(inner) == ["I called the bank."]


def test_no_narrative_stays_in_memory(monkeypatch):
    used = []
    original = spacy_loader.remember_parses

    @contextmanager
    def watched():
        with original() as parses:
            yield parses
            used.append(len(parses))

    monkeypatch.setattr(spacy_loader, "remember_parses", watched)
    engine = Engine()
    setup_default_pipeline(engine)
    for clean in (False, True):
        engine.transform(TransformRequest(text="I called the bank.", clean_report=clean), "default")
        assert used.pop() > 0
        assert "I called the bank." not in (spacy_loader._parses.get() or {})
