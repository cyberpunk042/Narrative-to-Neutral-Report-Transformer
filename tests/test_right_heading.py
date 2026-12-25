"""Everything stands under the heading where it belongs, and nobody is listed who is no person."""

import pytest

from factualreport import Engine, Options
from ntnrt.nlp.factuality import is_told_by_another, is_told_by_narrator
from ntnrt.nlp.spacy_loader import get_nlp


@pytest.fixture(scope="module")
def engine():
    return Engine()


@pytest.fixture(scope="module")
def sections(engine):
    def run(text, **options):
        found: dict[str, list] = {}
        for section in engine.run(text, Options(**options)).data.sections:
            found.setdefault(section.id, []).extend(section.items)
        return found
    return run


def _texts(found, *ids):
    return [item.text for id_ in ids for item in found.get(id_, [])]


@pytest.mark.parametrize("text", [
    "Mia told me that her teacher grabbed her.",
    "Marsh then lied to me, saying the system doesn't make mistakes.",
    "I later went to a second clinic and Dr. Ibrahim Youssef, license AL-8834, told me the medication was inappropriate.",
])
def test_what_others_told(text):
    assert is_told_by_another(get_nlp()(text)) and not is_told_by_narrator(get_nlp()(text))


@pytest.mark.parametrize("text", [
    "I walked over and asked Tull what was happening.",
    "I have emails dated Jan 19 proving I reported the heat.",
    "I told her that my shoulder hurt.",
])
def test_what_the_narrator_told(text):
    assert is_told_by_narrator(get_nlp()(text)) and not is_told_by_another(get_nlp()(text))


def test_the_narrators_own_question_is_no_claim_of_others(sections):
    found = sections("My neighbor Tull stood there. I walked over and asked Tull what was happening.")
    assert "reported_claims" not in found
    assert "I walked over and asked Tull what was happening" in _texts(found, "reservations")


def test_what_an_email_says_leaves_the_event_before_it(sections):
    found = sections("Priya Raghavan stood at the desk. I showed her the confirmation email on my phone — it clearly said March 5th.")
    assert any("showed" in text for text in _texts(found, "observed_events", "unclear_events"))
    assert "reported_claims" not in found


@pytest.mark.parametrize("text", ["I can be reached at 614-555-0289.", "You can reach me at 614-555-0289."])
def test_how_to_reach_the_narrator_is_no_reservation(sections, text):
    found = sections(f"Officer Hanson pushed me. {text}")
    assert "reservations" not in found
    assert text in _texts(found, "excerpts")  # It is not left out in silence


def test_not_just_x_but_y_denies_nothing(sections):
    found = sections("Dr. Steep refused to check the dose. That makes Steep not just arrogant but willfully negligent.")
    assert not [text for text in _texts(found, "denials") if "arrogant" in text]


def test_not_x_but_y_is_still_a_denial(sections):
    assert _texts(sections("I did not hit him but he pushed me."), "denials")


def test_a_filed_complaint_is_an_administrative_step(sections):
    text = "I filed a complaint with the Norwalk Housing Authority, case number NBA-24-0330."
    found = sections(text)
    assert _texts(found, "administrative_actions") == [text]
    assert "legal_allegations" not in found


def test_no_clause_next_to_its_sentence(sections):
    found = sections("The buyer committed fraud when he fabricated the claim.")
    texts = _texts(found, "legal_allegations")
    assert not [a for a in texts for b in texts if a != b and a.rstrip(".") in b]


@pytest.mark.parametrize("text", [
    'The delivery driver, a lean man with a goatee who goes by "Spike," threw the box onto my porch.',
    'A nurse whose name tag said "Deb" told me to wait.',
    'It was signed for by someone named "R. Petrov" and I did not get it.',
])
def test_a_nickname_is_no_quote(sections, text):
    assert not _texts(sections(text), "quotes", "quotes_unresolved")


@pytest.mark.parametrize("text", ['He said "Stop!" and left.', 'The man yelled "Useless" and left.', 'Officer Lee said "Go home."'])
def test_a_short_quote_stays_a_quote(sections, text):
    assert _texts(sections(text), "quotes", "quotes_unresolved")


@pytest.mark.parametrize("details", ["inline", "separate"])
def test_a_library_is_no_person(sections, details):
    found = sections("I went to the Franklin Public Library on March 5. Karen Marsh threw me out.", details=details)
    assert not [text for text in _texts(found, "parties") if "Place" in text or "Library" in text or "Franklin" in text]


def test_a_person_is_listed_once_and_without_a_possessive(sections):
    found = sections("Ruth Steinman pushed me. Ruth Steinman's case number is 44-1. Ruth Steinman left.")
    assert _texts(found, "parties").count("Ruth Steinman") == 1
    assert "Ruth Steinman's" not in _texts(found, "parties")


def test_the_owner_is_not_labelled_as_his_company(engine):
    report = engine.run(
        "I rent from Dunphy Properties. Robert Dunphy came on May 3. Dunphy said I owe more. Dunphy pushed me.",
        Options(details="separate"),
    )
    told = next(s.items[0].text for s in report.data.sections if s.id == "narrative")
    assert "Person 1 said I owe more" in told and "Person 1 pushed me" in told
    assert "Dunphy" not in report.to_json()


def test_one_company_has_one_label(engine):
    report = engine.run("I ordered shoes from SoleQuest Inc. on March 15. SoleQuest is a scam. SoleQuest kept my money.",
                        Options(details="separate"))
    assert "Company 2" not in report.text and "SoleQuest" not in report.to_json()
    assert "Company 1 Is" not in report.text  # "Inc." ends no sentence
