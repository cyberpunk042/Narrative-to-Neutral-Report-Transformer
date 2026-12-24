"""What the narrator does not simply state is never a fact, stands in the report once, and says how it was put."""

import pytest

from factualreport import Engine, Options
from ntnrt.nlp.factuality import Certainty, taken_back

pytestmark = pytest.mark.integration


@pytest.fixture(scope="module")
def engine():
    return Engine()


def sections(report):
    return {section.id: section.items for section in report.data.sections}


def reservations(report):
    return [(item.certainty, item.text) for item in sections(report).get("reservations", [])]


def facts(report):
    return [item.text for name in ("observed_events", "unclear_events") for item in sections(report).get(name, [])]


@pytest.mark.parametrize(("text", "certainty", "words"), [
    ("Maybe Officer Smith hit me.", "uncertain", "Maybe Officer Smith hit me"),
    ("Officer Smith almost hit me.", "uncertain", "Officer Smith almost hit me"),
    ("I think Officer Smith broke my window.", "believed", "Officer Smith broke my window"),
    ("It seemed Officer Smith pushed Robert.", "uncertain", "Officer Smith pushed Robert"),
    ("Officer Smith might have opened my bag.", "possible", "Officer Smith might have opened my bag"),
    ("If I had moved, Officer Smith would have shot me.", "possible",
     "If I had moved, Officer Smith would have shot me"),
    ("Officer Smith was unable to open my bag.", "intended", "Officer Smith was unable to open my bag"),
    ("I could not breathe.", "intended", "I could not breathe"),
    ("Officer Smith could not have opened my bag.", "possible", "could not have opened my bag"),
    ("Officer Smith would not open the door.", "unclear", "would not open the door"),
    ("Did Officer Smith open my bag?", "asked", "Did Officer Smith open my bag"),
])
def test_a_reservation_is_listed_once_with_how_it_was_put(engine, text, certainty, words):
    report = engine.run(text)
    listed = reservations(report)
    assert [kind for kind, _ in listed] == [certainty]
    assert words in listed[0][1]
    assert not facts(report) or certainty == "intended"
    assert "not_asserted" not in report.text and "Not Asserted" not in report.text


@pytest.mark.parametrize("text", [
    # The three shapes that used to be listed as facts
    "It could have been Officer Smith who pushed me.",
    "I'm not sure, but Officer Smith took my phone.",
    "Officer Smith grabbed my arm. At least I think that was the officer.",
    # Their relatives
    "It was probably Officer Smith who pushed me.",
    "It was not Officer Smith who pushed me.",
    "I am not certain but Officer Smith took my phone.",
    "I could be wrong, but Officer Smith took my phone.",
    "I don't know for sure, but Officer Smith kicked my car.",
    "Officer Smith took my phone, but I'm not sure.",
    "Officer Smith took my phone, although I'm not certain.",
    "Officer Smith grabbed my arm. I'm not sure it was Smith.",
    "Officer Smith grabbed my arm. It might have been someone else.",
])
@pytest.mark.parametrize("mode", ["report", "structured"])
def test_a_doubted_event_is_not_a_fact(engine, text, mode):
    report = engine.run(text, Options(mode=mode))
    assert facts(report) == []
    assert "denials" not in sections(report) or "was not Officer Smith" in text
    assert any(kind in {"uncertain", "possible", "denied"} for kind, _ in reservations(report)) or "was not" in text


@pytest.mark.parametrize("text", [
    "It was Officer Smith who pushed me.",
    "I'm not sure why, but Officer Smith took my phone.",
    "I was not sure what to do, but Officer Smith took my phone.",
    "Officer Smith took my phone. I think it was a new phone.",
    "Officer Smith took my phone. I'm not sure what he wanted.",
])
def test_doubt_about_something_else_leaves_the_fact(engine, text):
    assert len(facts(engine.run(text))) == 1


@pytest.mark.parametrize(("actor", "following", "doubted"), [
    ("Officer Smith", "At least I think that was the officer.", True),
    ("Officer Smith", "But I’m not 100% sure.", True),
    ("he", "I think it was him.", True),
    ("Officer Smith", "I think it was a kitchen knife.", False),
    ("The man", "I think it was the car.", False),
    ("Officer Smith", "I'm not sure why.", False),
    ("I", "I'm not sure.", False),
    (None, "I'm not sure.", False),
])
def test_the_next_sentence_takes_it_back(actor, following, doubted):
    assert bool(taken_back(actor, following)) is doubted


def test_belief_and_what_others_said_are_told_apart(engine):
    data = engine.run("I think Officer Smith broke my window. My neighbor said Officer Smith laughed.").result
    kinds = {event.description: event.certainty for event in data.events if event.certainty}
    assert set(kinds.values()) == {"believed", "reported"}


@pytest.mark.parametrize(("text", "certainty"), [
    ("I believe Officer Smith pushed me because I had reported a problem.", "believed"),
    ("My neighbor said that she knew Officer Smith opened my bag.", "reported"),
])
def test_only_what_somebody_said_is_a_reported_claim(engine, text, certainty):
    """The first sentence holds the word "reported", but nobody told the narrator anything."""
    found = sections(engine.run(text))
    assert ("reported_claims" in found) is (certainty == "reported")
    kinds = {item.certainty for name in ("reported_claims", "reservations") for item in found.get(name, [])}
    assert kinds == {certainty}


def test_what_the_narrator_knows_is_not_called_a_claim(engine):
    """"I know" is neither a belief nor something somebody said: the report must not pretend to know."""
    events = engine.run("I know Officer Smith opened my bag.").result.events
    assert {event.certainty for event in events if event.factuality == "reported"} <= {"unclear"}


def test_nothing_is_printed_twice(engine):
    text = (
        "Maybe he hit the door. My neighbor said Officer Smith laughed. I did not hit anyone. "
        "If I had moved, Officer Smith would have shot me. Why did he stop me? He tried to open the trunk."
    )
    found = sections(engine.run(text))
    listed = [item.text.rstrip(".") for name in ("reservations", "denials", "reported_claims") for item in found[name]]
    assert len(listed) == len(set(listed))
    others = {item.text for name in ("excerpts", "unresolved_events") for item in found.get(name, [])}
    assert not others & set(listed)


def test_a_plain_statement_has_no_certainty(engine):
    report = engine.run("Officer Smith opened my bag.")
    assert "reservations" not in sections(report)
    assert {item.certainty for item in sections(report)["observed_events"]} == {None}


def test_the_schema_names_every_value_and_what_a_missing_one_means():
    from factualreport.result import Item

    about = Item.model_fields["certainty"].description
    assert all(value.value in about for value in Certainty)
    assert "NOT that the narrator is certain" in about
