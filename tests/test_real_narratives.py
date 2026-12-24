"""
Faults that published real narratives brought to light.

The sentences are our own, modelled on the faults. The narratives came from the CFPB
complaint archive and NASA ASRS report sets; see docs/STATE_OF_NTNRT.md, section 5.12.
"""

import pytest

from ntnrt.core.context import TransformRequest
from ntnrt.core.engine import Engine
from ntnrt.pipelines import setup_default_pipeline
from ntnrt.render.event_generator import get_strict_event_sentences
from ntnrt.render.verbatim import NARRATIVE_NOTE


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


def _to_check(engine, text: str) -> list[str]:
    result = engine.transform(TransformRequest(text=text), "default")
    return [doubt.text for segment in result.segments for doubt in segment.doubts]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("The lender is in violation of state law.", "The lender is in alleged violation of state law."),
        ("This is a violation of my rights.", "This is described as a violation of my rights."),
        ("They are breaking the law by calling me at work.",
         "They are allegedly breaking the law by calling me at work."),
        ("They committed years of fraud against my family.",
         "They allegedly committed years of fraud against my family."),
        ("The clerk is committing identity theft.", "The clerk is allegedly committing identity theft."),
        ("They sent false information to my employer.",
         "They sent allegedly false information to my employer."),
        ("It is a falsified bill.", "It is an allegedly falsified bill."),
        ("The bank continues to harass my sister.", "The bank continues to allegedly harass my sister."),
        ("I asked them to stop harassing us.", "I asked them to stop allegedly harassing us."),
        ("They keep harrasing me.", "They keep allegedly harrasing me."),
        ("I will call a lawyer about the constant harassment.",
         "I will call a lawyer about the alleged constant harassment."),
        ("They told me I had been late which is a complete lie.",
         "They told me I had been late which is described as a complete lie."),
        ("They wrote about this illegally reported information.",
         "They wrote about this allegedly illegally reported information."),
        ("They are illegally and inaccurately reporting my loan.", "They are inaccurately reporting my loan."),
        ("They sold the debt to a law breaking junk debt collector.",
         "They sold the debt to an allegedly law breaking junk debt collector."),
        ("They are taking advantage of seniors.", "They are allegedly taking advantage of seniors."),
        ("The bank has a blatant disregard for my rights.",
         "The bank has an alleged blatant disregard for my rights."),
        ("They sold my loan to a law breaking collector.",
         "They sold my loan to an allegedly law breaking collector."),
    ],
)
def test_accusations_as_real_writers_make_them(engine, text, expected):
    assert _narrative(engine, text) == expected


@pytest.mark.parametrize(
    ("text", "words"),
    [
        ("The attorney threatened to illegally garnish my wages.", "illegally"),
        ("They closed my account without my consent.", "without my consent"),
        ("I was deceived at the closing.", "deceived"),
        ("I had been lied to about the fee.", "lied to"),
        ("I was ripped off.", "ripped off"),
        ("They forced me to sign the form.", "forced me to"),
        ("They hid the fees from me.", "hid"),
        ("They acted in bad faith.", "in bad faith"),
        ("I was scammed.", "scammed"),
        ("I will not continue to be harassed by this company.", "harassed"),
        ("They report information that they know is false.", "know"),
        ("The claim is false.", "false"),
        ("My bill had unauthorized charges.", "unauthorized"),
        ("They filed five inquiries in an attempt to harm my credit.", "in an attempt to harm"),
        ("Please stop any further retaliation against me.", "retaliation"),
        ("A caller tried to pose as my bank.", "pose as"),
        ("I am a victim of the bank's scam.", "scam"),
        ("Please investigate the fraud that the bank committed.", "fraud"),
    ],
)
def test_accusations_too_unclear_to_reword_are_listed(engine, text, words):
    assert _narrative(engine, text) == text
    assert words in _to_check(engine, text)


@pytest.mark.parametrize(
    "text",
    [
        "There was no violation of the policy.",
        "He was not in violation of the lease.",
        "He accused me of violating the law.",
        "She said I violated her rights.",
        "She told me to stop harassing her.",
        "I was not lied to.",
        "Nobody forced me to sign.",
        "I got a parking violation.",
        "They told me the claim was false.",
        "I had a false alarm.",
        "I was not scammed.",
        "Was I scammed?",
        "She told me I had been scammed.",
        "There was no unauthorized use.",
        "The nurse posed for a photo.",
        "Please tell me about any fraudulent charges.",
        "He asked me to take advantage of the discount.",
        "I called the police because I am a victim of identity theft.",
        "The data breach exposed my records.",
    ],
)
def test_no_accusation_is_made_up(engine, text):
    assert _narrative(engine, text) == text
    assert _to_check(engine, text) == []
