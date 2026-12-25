"""Who counts as a witness, and how the report says so."""

import pytest

from ntnrt.core.context import TransformRequest
from ntnrt.core.engine import Engine
from ntnrt.output.structured import build_structured_output
from ntnrt.pipelines import setup_default_pipeline

CASES = [
    ("My neighbor, Marcus Johnson, happened to be walking his dog and witnessed the entire horrifying assault.", ['Marcus Johnson']),
    ("Patricia Chen, who lives across the street, came out onto her porch and also saw everything.", ['Patricia Chen']),
    ("A customer recorded everything.", ['the customer']),
    ("Two people saw him hit me.", ['two people']),
    ("Ana Ruiz and Tom Hale watched the whole thing.", ['Ana Ruiz', 'Tom Hale']),
    ("Marcus Johnson came outside. He saw the officer push me.", ['Marcus Johnson']),
    ("Marcus Johnson told me he saw what happened.", ['Marcus Johnson']),
    ("The accident was witnessed by Dana Price.", ['Dana Price']),
    ("My sister, Laura Bell, heard him threaten me.", ['Laura Bell']),
    ("Marcus Johnson did not see anything.", []),
    ("Nobody saw the accident.", []),
    ("If Dana Price had seen the accident, she would have called me.", []),
    ("Dana Price saw the letter on my desk.", []),
    ("My manager watched the video of the incident.", []),
    ("Dana Price heard that he was fired.", []),
    ("Dr. Lee saw me the next morning.", []),
    ("I saw everything.", []),
    ("Officer Jenkins saw me reach for my phone.", []),
    ("Did Dana Price see the accident?", []),
    ("A notary witnessed the signature.", []),
    ("Dana Price works at the front desk.", []),
    ("Dana Price is a witness.", ['Dana Price']),
    ("My coworker, Elena Petrov, was standing next to me and saw the whole incident.", ['Elena Petrov']),
    ("The cashier watched him shove me into the counter.", ['the cashier']),
    ("Omar Haddad filmed the arrest on his phone.", ['Omar Haddad']),
    ("A woman across the street saw him kick my dog.", ['a woman']),
    ("Two of my classmates heard her call me a liar.", ["two of Reporter's classmates"]),
    ("The fight was seen by the bus driver.", ['the bus driver']),
    ("Nina Kovac was in the hallway. She heard everything.", ['Nina Kovac']),
    ("Paul Whitaker says he saw the car hit me.", ['Paul Whitaker']),
    ("Rosa Diaz, who was in the next room, heard the whole argument.", ['Rosa Diaz']),
    ("My brother saw me fall down the stairs.", ["Reporter's brother"]),
    ("The security guard and a passenger saw what he did.", ['the security guard', 'a passenger']),
    ("Greg Olsen was a witness to the crash.", ['Greg Olsen']),
    ("My witnesses are Tara Singh and Leo Grant.", ['Tara Singh', 'Leo Grant']),
    ("On May 3rd Priya Nair witnessed my supervisor screaming at me.", ['Priya Nair']),
    ("Several bystanders recorded the incident.", ['several bystanders']),
    ("Ivan Horvat looked out of the window and saw the men dragging me away.", ['Ivan Horvat']),
    ("My landlord saw the broken window.", []),
    ("Elena Petrov never saw the fight.", []),
    ("Elena Petrov said she did not hear the argument.", []),
    ("Maybe Omar Haddad saw the crash.", []),
    ("I asked Omar Haddad whether he saw the crash.", []),
    ("Omar Haddad could have seen the attack.", []),
    ("There were no witnesses.", []),
    ("Rosa Diaz saw the accident on the news.", []),
    ("My lawyer, Jennifer Walsh, saw the police report.", []),
    ("Dr. Stone saw the bruises on my arm.", []),
    ("The bank recorded the call.", []),
    ("My camera recorded the whole incident.", []),
    ("Paul Whitaker heard about the incident from my wife.", []),
    ("Tara Singh saw that the door was open.", []),
    ("Greg Olsen saw a doctor after the accident.", []),
    ("We watched the fight on television.", []),
    ("Leo Grant was at work that day.", []),
    ("Officer Dunn heard me knock on the door.", []),
    ('Officer Dunn said "Marcus Johnson saw everything."', []),
    ("I want Nina Kovac to see what happened to my car.", []),
    ("The court will hear the whole case in June.", []),
    ("Priya Nair was promoted after the incident.", []),
    ("One of the passengers who witnessed the events spoke to me.", ['one of the passengers']),
    ("Hana Sato and her brother heard him yelling at me.", ['Hana Sato']),
    ("My friend Lucas Meyer filmed it all.", ['Lucas Meyer']),
    ("Everything was recorded by a tourist.", ['a tourist']),
    ("My aunt watched them drag me out of the shop.", ["Reporter's aunt"]),
    ("Viktor Orlov confirmed that he heard the threats.", ['Viktor Orlov']),
    ("Another passenger saw the driver punch me.", ['another passenger']),
    ("My son saw his teacher hitting another child.", ["Reporter's son"]),
    ("Amir Nasser witnessed it and called the police.", ['Amir Nasser']),
    ("The only witness was Julia Weber.", ['Julia Weber']),
    ("A nurse saw me being pushed out of the bed.", ['a nurse']),
    ("Someone in the crowd recorded the officers beating me.", ['someone']),
    ("Hana Sato saw he was angry.", []),
    ("My aunt watched television all evening.", []),
    ("Lucas Meyer heard a noise.", []),
    ("Viktor Orlov saw my car in the driveway.", []),
    ("Nobody except me heard the threat.", []),
    ("I do not think Julia Weber saw the fight.", []),
    ("Amir Nasser would have witnessed the assault if he had stayed.", []),
    ("My manager will see what happened on the recording.", []),
    ("The nurse recorded my blood pressure.", []),
    ("The teacher saw my son at the park.", []),
    ("Hana Sato refused to watch the fight.", []),
    ("A nurse told me that Lucas Meyer heard the insults.", []),
    # The two misses the police stories showed (STATE_OF_NTNRT 5.19): a bare "it" after a
    # direct-perception verb, and a name in brackets after "witness".
    ("Rosa Diaz did observe it through the window.", ['Rosa Diaz']),
    ("Rosa Diaz saw it.", ['Rosa Diaz']),
    ("Rosa Diaz heard it.", []),  # hearsay: "heard about it" is not perceiving the event
    ("The witness [Marcus Johnson] said he saw everything.", ['Marcus Johnson']),
    ("The witness — Tara Singh — stated he saw everything.", ['Tara Singh']),
]


@pytest.fixture(scope="module")
def engine():
    engine = Engine()
    setup_default_pipeline(engine)
    return engine


@pytest.mark.parametrize(("text", "expected"), CASES)
def test_who_is_a_witness(engine, text, expected):
    result = engine.transform(TransformRequest(text=text), "default")
    assert sorted(e.label for e in result.entities if e.is_witness) == sorted(expected)


def test_report_says_whose_word_it_is(engine):
    text = "My neighbor, Marcus Johnson, came out. My neighbor saw everything. A rude customer filmed him."
    result = engine.transform(TransformRequest(text=text), "default")
    assert "• Marcus Johnson (Reporter's neighbor; witness, according to Reporter)" in result.rendered_text
    assert "• the customer (not named; witness, according to Reporter)" in result.rendered_text


def test_clean_report_keeps_the_witness_but_not_the_name(engine):
    text = "Marcus Johnson saw the man push me."
    result = engine.transform(TransformRequest(text=text, clean_report=True), "default")
    assert "Marcus" not in result.rendered_text
    assert "(witness, according to Reporter)" in result.rendered_text


def test_json_marks_witnesses(engine):
    text = "Marcus Johnson saw the man push me. Dana Price was at work."
    result = engine.transform(TransformRequest(text=text), "default")
    output = build_structured_output(result, text)
    assert {e.label: e.attributes for e in output.entities if e.label in ("Marcus Johnson", "Dana Price")} == {
        "Marcus Johnson": {"witness": True}, "Dana Price": {},
    }
