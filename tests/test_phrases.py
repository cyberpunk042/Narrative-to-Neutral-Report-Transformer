"""Subjects and complements: an event must not lose or change what the sentence says."""

import pytest

from nnrt.nlp.phrases import (
    direct_object,
    is_job_title_misparse,
    noun_phrase,
    place_adverbs,
    verb_complement,
)
from nnrt.nlp.relations import find_relations
from nnrt.nlp.spacy_loader import get_nlp
from nnrt.nlp.voice import subject
from nnrt.passes.p30_extract_identifiers import _is_valid_date, _is_valid_time
from nnrt.render.structured_v2 import _shorten

pytestmark = pytest.mark.unit


def find(text: str, word: str):
    return next(t for t in get_nlp()(text) if t.text == word)


@pytest.mark.parametrize("text, verb, expected", [
    ("A white van driven by Oscar Lund came out of a side street.", "came", "A white van"),
    ("My landlord, Mr. Victor Crane, entered my apartment.", "entered", "Victor Crane"),
    ("Officer Jenkins, badge number 4821, jumped out of the car.", "jumped", "Officer Jenkins"),
    ("An elderly woman named Mrs. Patricia Chen came outside.", "came", "Patricia Chen"),
    ("The man who lives next door shouted at me.", "shouted", "The man"),
])
def test_noun_phrase(text, verb, expected):
    assert noun_phrase(subject(find(text, verb))) == expected


@pytest.mark.parametrize("text, verb, expected", [
    ("I stopped paying rent in March.", "stopped", "paying rent in March"),
    ("I walked over and banged on his door.", "walked", "over"),
    ("I walked over and banged on his door.", "banged", "on his door"),
    ("On April 14th she came home with a bruise.", "came", "home with a bruise"),
    ("He laughed.", "laughed", None),
])
def test_verb_complement(text, verb, expected):
    assert verb_complement(find(text, verb)) == expected


@pytest.mark.parametrize("text, verb, expected", [
    ("I called Kevin and he hung up on me.", "called", "Kevin"),
    ("He hit the wall.", "hit", "wall"),
    ("He walked away.", "walked", None),
])
def test_direct_object(text, verb, expected):
    found = direct_object(find(text, verb))
    assert (found.text if found else None) == expected


def test_place_adverb_after_the_object():
    text = "Sergeant Williams pulled the officers aside."
    assert place_adverbs(find(text, "pulled"), find(text, "officers")) == ["aside"]


@pytest.mark.parametrize("text, verb, expected", [
    ("I am cleaning lady in hotel since 2019.", "cleaning", True),
    ("He was grabbing my arm.", "grabbing", False),
    ("I am cleaning the house.", "cleaning", False),
])
def test_job_title_misparse(text, verb, expected):
    assert is_job_title_misparse(find(text, verb)) is expected


@pytest.mark.parametrize("text, expected", [
    ("my supervisor, Karen Doyle, called", [("supervisor", "Karen Doyle")]),
    ("My landlord, Mr. Victor Crane, entered", [("landlord", "Victor Crane")]),
    ("he took my phone, Karen said", []),
    ("his wife, Ellen, screamed", []),
])
def test_relations(text, expected):
    assert [(r.relation, r.name) for r in find_relations(text)] == expected


@pytest.mark.parametrize("value, valid", [
    ("six years", False), ("two days", False), ("the past two weeks", False),
    ("March 3rd, 2025", True), ("last Saturday", True), ("2019", True),
])
def test_durations_are_not_dates(value, valid):
    assert _is_valid_date(value)[0] is valid


@pytest.mark.parametrize("value, valid", [
    ("7 PM", True), ("2 AM", True), ("30 PM", False), ("one night", False), ("midnight", True),
])
def test_only_clock_times_are_times(value, valid):
    assert _is_valid_time(value)[0] is valid


def test_shortened_text_ends_at_a_word_and_says_so():
    text = "My landlord, Mr. Victor Crane, entered my apartment on the date of February 1st, 2025"
    assert _shorten(text) == text[: text.index(" 1st")] + " …"
