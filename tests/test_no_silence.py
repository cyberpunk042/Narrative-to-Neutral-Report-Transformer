"""An accusing word is reworded, attributed or listed, never passed over: quality milestone, step 2."""

import re

import pytest

from factualreport import Engine
from ntnrt.nlp.accusing_words import _first_words, _forms, _pattern, find_misspelled
from ntnrt.nlp.doubtful import ACCUSATION, OPINION, find_doubts


def _listed(text):
    return [(text[d.start:d.end], d.kind) for d in find_doubts(text)]


@pytest.mark.parametrize(("text", "word"), [
    ("I sent them evidence of fraud.", "fraud"),
    ("They have committed years of fraud against me.", "fraud"),
    ("I want an apology for the harassment.", "harassment"),
    ("They keep a record that they know is fraudulent.", "fraudulent"),
    ("They are not entitled to act as an unlawful collector.", "unlawful"),
    ("I will dispute this illegal bill.", "illegal"),
    ("They acted in violation of state law.", "violation"),
    ("The statement was untrue.", "untrue"),
    # The words and phrases the two-judge measurement found missed on new text
    # (docs/milestones/two_judges.md): ordinary accusing words in an unexpected form,
    # and phrases with no accusing word in them.
    ("It was a scheme to take my money.", "scheme"),
    ("The whole thing was a con.", "con"),
    ("It was a trick to get my signature.", "trick"),
    ("He antagonized me at every turn.", "antagonized"),
    ("He flouted the rules openly.", "flouted"),
    ("She gaslit me about what happened.", "gaslit"),
    ("He stonewalled every request.", "stonewalled"),
    ("They blacklisted me in the industry.", "blacklisted"),
    ("He set me up to fail from the start.", "set me up to"),
    ("They swept it under the rug.", "swept it under the rug"),
    ("She was unlicensed to practice.", "unlicensed"),
    # The structural method: an idiom verb with a particle and the narrator as its
    # object, asserted by the narrator. No accusing word is in any of these.
    ("They pushed me around all week.", "pushed me around"),
    ("She cut me loose from the account.", "cut me loose"),
    ("They screwed me over on the deal.", "screwed me over"),
    ("They locked me out of my own account.", "locked me out"),
    ("He ripped me off twice.", "ripped me off"),
    ("They threw me under the bus.", "threw me under"),
    ("She hung me out to dry.", "hung me out"),
])
def test_an_accusation_in_passing_is_listed(text, word):
    assert (word, ACCUSATION) in _listed(text)


@pytest.mark.parametrize(("text", "word"), [
    ("I feel this is unfair.", "unfair"),
    ("I think he is corrupt.", "corrupt"),
    ("It seems like they are a scam.", "scam"),
])
def test_an_opinion_is_listed_as_one(text, word):
    assert _listed(text) == [(word, OPINION)]


@pytest.mark.parametrize("text", [
    "I called the fraud department.",
    "I filed an identity theft report.",
    "I signed a fraud affidavit.",
    "I reported the theft.",
    "They told me that he was a liar.",
    "They accused me of fraud.",
    "I did not steal the wallet.",
    "I defrauded the bank.",
    "Did he commit fraud?",
    "No money was stolen.",
    "A collector may not use unfair means.",
    "They sent it to the wrong address.",
    "The bank had a security breach.",
    "The smoke dissipated.",
    "He was rude and careless.",
    # The same idiom verbs, used literally or without the narrator as object:
    # the structural method must not read a particle as an accusation.
    "She walked me out to the car.",
    "He looked me up in the directory.",
    "She called me up to chat.",
    "He set up the meeting for Tuesday.",
    "They set the table.",
    "He said he set me up.",
    "Did he set me up?",
    "He did not set me up.",
    "I set myself up for this.",
])
def test_these_are_not_added(text):
    """Weak words, names, denials, admissions, questions, rules and other people's words."""
    assert [item for item in _listed(text) if item[0] not in {"rude", "careless"}] == []


def test_what_the_narrative_marks_is_not_listed_again():
    report = Engine().run("The clerk stole my card. Officer Smith lied to me.")
    assert not [s for s in report.data.sections if s.id == "please_check"]


@pytest.mark.parametrize(("text", "wrong"), [
    ("He was dishonnest.", ["dishonnest"]),
    ("The system is corupt.", ["corupt"]),
    ("They acted malicously.", ["malicously"]),
    ("The flight left during my career.", []),
    ("I was faxing a form to Mr. Frauder.", []),  # English, and a name
])
def test_misspelled_accusations_are_found(text, wrong):
    assert [text[start:end] for start, end in find_misspelled(text)] == wrong


def test_a_misspelling_is_still_found_after_it_was_read_before():
    """The language model remembers every word it reads, so its memory is no dictionary."""
    text = "The manager was dishonnest."
    assert find_misspelled(text)
    assert find_misspelled(f"Again: {text}")


def test_a_repeated_word_is_printed_once_and_kept_in_the_data():
    report = Engine().run(
        "They are not entitled to act as an unlawful collector. I went home. "
        "They are not entitled to act as an unlawful agent."
    )
    [section] = [s for s in report.data.sections if s.id == "please_check"]
    assert [item.text for item in section.items] == ["unlawful", "unlawful"]
    page = report.text.split(section.title, 1)[1].split("RAW NEUTRALIZED", 1)[0]
    assert page.count('• "unlawful"') == 1
    assert f'"unlawful" ({ACCUSATION}, 2 times)' in page
    assert "Reporter's sentence: They are not entitled to act as an unlawful collector." in page


@pytest.mark.parametrize("kind", [
    "verb", "act", "person", "quality", "manner", "check-verb", "check-act", "check-person", "check-quality",
])
def test_the_quick_check_never_hides_a_word_from_the_long_pattern(kind):
    """The long pattern runs only when a first word is present, so every entry needs one."""
    for form in _forms(kind):
        assert form[0].isalnum() and form.split()[0] not in {"someone's", "one's"}, form
        assert re.match(r"\w+", form.lower())[0] in _first_words(kind)
        assert _pattern(kind).search(form.replace("someone's", "my").replace("one's", "my"))
