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


_SENTENCES = [
    "Officer Daniel Marsh grabbed my left arm.", "I was rear-ended by a van on Route 9.",
    "She said \"get out\" and slammed the door.", "On March 5th, 2024 at 9 PM he left.", "Stop!",
]


def _read(doc):
    return [(t.text, t.tag_, t.pos_, t.dep_, t.head.i, t.lemma_, t.ent_type_, t.is_sent_start) for t in doc]


def test_parsed_together_is_the_same_as_one_by_one():
    nlp = spacy_loader.get_nlp()
    with spacy_loader.remember_parses():
        alone = [_read(nlp(s)) for s in _SENTENCES]
    with spacy_loader.remember_parses() as parses:
        nlp.read_ahead(_SENTENCES)
        assert list(parses) == _SENTENCES
        assert [_read(nlp(s)) for s in _SENTENCES] == alone


def test_reading_ahead_leaves_out_what_is_known():
    nlp = spacy_loader.get_nlp()
    with spacy_loader.remember_parses():
        known = nlp(_SENTENCES[0])
        nlp.read_ahead(_SENTENCES)
        assert nlp(_SENTENCES[0]) is known


def test_nobody_gets_a_parse_without_entities_by_mistake():
    nlp = spacy_loader.get_nlp()
    with spacy_loader.remember_parses():
        part = nlp.without_entities(_SENTENCES[0])
        assert nlp.without_entities(_SENTENCES[0]) is part and not part.ents
        whole = nlp(_SENTENCES[0])
        assert whole.ents
        assert nlp.without_entities(_SENTENCES[0]) is whole
        assert [x[:6] for x in _read(part)] == [x[:6] for x in _read(whole)]


def test_short_sentences_are_not_kept_either():
    """The name rules kept pieces of a narrative for the next report."""
    from ntnrt.nlp import accusing_words, proper_names

    assert not hasattr(proper_names._parse, "cache_info") and not hasattr(accusing_words._parse, "cache_info")
