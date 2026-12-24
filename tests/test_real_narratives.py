"""
Faults that published real narratives brought to light.

The sentences are our own, modelled on the faults. The narratives came from the CFPB
complaint archive and NASA ASRS report sets; see docs/STATE_OF_NNRT.md, section 5.12.
"""

import pytest

from nnrt.cli.main import setup_default_pipeline
from nnrt.core.context import TransformRequest
from nnrt.core.engine import Engine
from nnrt.render.event_generator import get_strict_event_sentences
from nnrt.render.verbatim import NARRATIVE_NOTE


@pytest.fixture(scope="module")
def engine():
    engine = Engine()
    setup_default_pipeline(engine)
    return engine


def _narrative(engine, text: str) -> str:
    report = engine.transform(TransformRequest(text=text), "default").rendered_text
    return report.split(NARRATIVE_NOTE)[1].replace("═", "").strip()


def _events(engine, text: str) -> list[str]:
    result = engine.transform(TransformRequest(text=text), "default")
    return get_strict_event_sentences(segments=result.segments, entities=result.entities)


@pytest.mark.parametrize(
    "text",
    [
        "At no time was I ever told about the fee.",
        "The clerk said at no time was I ever told about the fee.",
        "The valve for the second tank should have been closed and tagged.",
        "They said they would not honor it; that I had now been given the new offer.",
        "Nor was I given a phone call.",
        "I have never been late on this loan or have missed payments.",
        "Had the bag being sealed and tied it was agreed amongst the crew.",
        "Request Acme Funding, LLC remove the information from the file.",
        "I feel my report was neglected by her.",
    ],
)
def test_what_did_not_happen_is_no_event(engine, text):
    assert _events(engine, text) == []


@pytest.mark.parametrize(
    ("text", "wrong"),
    [
        ("A passenger stopped me. I alerted the Captain and he called Operations.", "called Operations"),
        ("I drove to a branch which was far from my work and completed the form.", "branch completed"),
        ("I reviewed the manual and the First Officer reviewed the handbook.", "Reporter reviewed the handbook"),
        ("I reviewed the manual and the First Officer reviewed the handbook.", "and the First Officer"),
        ("The window looked normal apart from the light was illuminated on the wall.", "window was illuminated"),
        ("The guest told me that they had called and they stated it was OK, plus the board had flown before.",
         "board flew"),
        ("I lost opportunities due to this illegally reported information.", "Reporter reported"),
        ("A collector was calling about a loan I had taken out in 2013.", "took out in 2013"),
    ],
)
def test_nobody_is_credited_with_what_others_did(engine, text, wrong):
    assert not any(wrong in event for event in _events(engine, text))


@pytest.mark.parametrize(
    ("text", "event"),
    [
        ("I have paid almost {$19.00} so far.", "Reporter paid almost $19.00."),
        ("I have submitted a complaint to the bureau.", "Reporter submitted a complaint to the bureau."),
        ("Person X (without permission) placed his hands on the controls.",
         "Person X placed the hands on the controls."),
        ("The box was opened and searched.", "The box was searched."),
    ],
)
def test_events_keep_amounts_and_wording(engine, text, event):
    assert event in _events(engine, text)


@pytest.mark.parametrize(
    "text",
    [
        "It is illegal for any collector to harass an individual at work.",
        "I got a letter stating I am Delinquent.",
        "These people threatened me.",
        "She has written emails and tried to contact them by phone.",
        "If they had pulled aggressively enough they could have stalled.",
        "They let it dry completely.",
        "This is so beyond illegal!",
        "I feel this is so unfair.",
        "And I said absolutely not!",
        "It was signed under penalty of perjury.",
        "They gave us an aircraft with excessive heat in the cabin.",
        "Please help ... this is not mine to owe.",
        "I paid the fee , and nobody answered!!!",
    ],
)
def test_left_as_written(engine, text):
    assert _narrative(engine, text) == text


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("My card was used fraudulently in Ohio.",
         "My card was used in a manner alleged to be fraudulent in Ohio."),
        ("They sold a fraudulent loan to my bank.",
         "They sold an allegedly fraudulent loan to my bank."),
        ("They are willfully breaching their duties.",
         "They are allegedly willfully breaching their duties."),
        ("Clearly, in our situation the checklist was not enough.",
         "In our situation the checklist was not enough."),
        ("The bank falsely and unlawfully advised me to wait.", "The bank advised me to wait."),
        ("The following unfair or deceptive act occurred.",
         "The following allegedly unfair or deceptive act occurred."),
        ("He tried to hit me.", "He appeared to try to hit me."),
    ],
)
def test_the_claim_survives_its_attribution(engine, text, expected):
    assert _narrative(engine, text) == expected


def test_removed_intent_is_listed(engine):
    result = engine.transform(
        TransformRequest(text="The bank is knowingly sending statements late."), "default"
    )
    assert "knowingly" in result.rendered_text
