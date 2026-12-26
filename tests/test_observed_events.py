"""One clause at a time: what counts as an observed event, and how it is stated."""

import pytest

from ntnrt.nlp.observed_events import is_told, observed_events
from ntnrt.render.event_generator import conjugate_past_tense

NAMES = ["Smith", "Marcus Johnson", "Karen Doyle", "Laura Shaw", "Webb", "Pike", "Jones"]


def events(text: str) -> list[str]:
    return observed_events(text, NAMES, conjugate_past_tense)


@pytest.mark.parametrize("text", [
    # It did not happen, or not quite
    "Officer Smith almost hit me with his car.",
    "I nearly fell down the stairs.",
    "I barely touched Officer Smith.",
    "Officer Smith was going to hit me.",
    "Officer Smith would have hit me.",
    "Officer Smith wanted to grab me.",
    "Officer Smith pretended to search my car.",
    "Officer Smith supposedly searched my car.",
    "In my dream Officer Smith shot me.",
    # Someone else says so, or nobody does
    "I was told that Officer Smith had searched my house.",
    "Everyone knows that Officer Smith kicked my dog.",
    "Did Officer Smith push me?",
    "I don't remember if he grabbed me.",
    # A habit, a label, a judgment, a figure of speech
    "Karen Doyle used to throw folders at me.",
    "Officer Smith called me a liar.",
    "The incident left me shaken.",
    "I was raped by Officer Smith.",
    "I was assaulted.",
])
def test_not_an_observed_event(text):
    assert events(text) == []


@pytest.mark.parametrize("text", [
    "Karen Doyle hit Laura Shaw and she pushed her.",
    "Officer Smith hit Marcus Johnson. He fell on the ground.",
    "Officer Smith talked to my brother. He kicked the door.",
    "I saw Officer Smith's partner. He pushed me.",
    "Marcus Johnson's brother came in. He pushed me.",
    "A man and another man came in. He punched me.",
    "Marcus Johnson helped Officer Smith. I thanked him. He gave me a card.",
    "I found my father on the floor. Laura Jones was in the hallway. I kicked him.",
    "My father was hurt. When Dr. Jones came in I pushed him.",
])
def test_two_candidates_name_nobody(text):
    for pronoun_event in ("pushed", "fell", "kicked", "punched", "gave"):
        assert not [e for e in events(text) if pronoun_event in e]


@pytest.mark.parametrize("text, expected", [
    ("Mrs. Webb called Mr. Pike. He hung up on her.", "Pike hung up on Webb."),
    ("Marcus Johnson was there. Karen Doyle came in. She pushed me.",
     "Karen Doyle pushed Reporter."),
    ("A passenger stood up. He kicked the door.", "The passenger kicked the door."),
    ("A nurse gave me a pill and she closed the door.", "The nurse closed the door."),
    ("I work as a bus driver. Marcus Johnson came in. He grabbed the wheel.",
     "Marcus Johnson grabbed the wheel."),
    ("Officer Smith came in. I was not ready. He took my phone.", "Smith took Reporter's phone."),
])
def test_one_candidate_is_named(text, expected):
    assert expected in events(text)


@pytest.mark.parametrize("text, expected", [
    ("I was leaving the house.", ["Reporter was leaving the house."]),
    ("I was hit by a car.", ["A car hit Reporter."]),
    ("I was bitten by a dog.", ["A dog bit Reporter."]),
    ("Officer Smith was hit by Marcus Johnson.", ["Marcus Johnson hit Officer Smith."]),
    ("I was held for six hours.", ["Reporter was held for six hours."]),
    ("Marcus Johnson was taken to the hospital by ambulance.",
     ["Marcus Johnson was taken to the hospital."]),
    ("Officer Smith stopped hitting me.", ["Officer Smith stopped hitting Reporter."]),
    ("Karen Doyle refused to help me.", ["Karen Doyle refused to help Reporter."]),
    ("I saw a man in a red jacket punch a cyclist.",
     ["A man in a red jacket punched a cyclist."]),
    ("I took him to Dr. Stone, who photographed the bruise.",
     ["Dr. Stone photographed the bruise."]),
    ("One of the boys, Marcus Johnson, bit the driver.", ["Marcus Johnson bit the driver."]),
    ("My roommate Marcus Johnson borrowed my car.", ["Marcus Johnson borrowed Reporter's car."]),
    ("On June 1st, 2025 a tall passenger kicked the door.", ["A tall passenger kicked the door on June 1st, 2025."]),
    ("A drunk passenger kicked the door.", ["A passenger kicked the door."]),
    ("I called 911 to report a fight.", ["Reporter called 911."]),
    ("Officer Smith forced me to sit down.", []),
    ("Officer Smith approached me with his hand on his gun.",
     ["Officer Smith approached Reporter."]),
    ("Officer Smith grabbed my arm with excessive force.",
     ["Officer Smith grabbed Reporter's arm."]),
])
def test_how_it_is_stated(text, expected):
    assert events(text) == expected


@pytest.mark.parametrize("name", ["Neil Ash", "Philip Sutton", "Raymond Sutton", "Walter Lawson"])
def test_calling_a_doctor_does_not_depend_on_who_called(name):
    """The parser reads "called a doctor" like "called me a liar" after some names."""
    text = f"I was on the floor. The manager, {name}, called a doctor. He called me a liar."
    events = observed_events(text, [name], lambda verb: verb)
    assert f"{name} called a doctor." in events
    assert not any("liar" in event for event in events)


def unclear(text: str) -> list[str]:
    found: list[str] = []
    observed_events(text, NAMES, conjugate_past_tense, found)
    return found


@pytest.mark.parametrize(("text", "expected"), [
    ("The bank closed my account.", ["The bank closed Reporter's account."]),
    ("My account was closed by the bank.", ["The bank closed Reporter's account."]),
    ("My loans were sold.", ["Reporter's loans were sold."]),
    ("My loans have been sold.", ["Reporter's loans were sold."]),
    ("I tried to log in to my account.", ["Reporter tried to log in to Reporter's account."]),
    ("My husband and I refinanced our home.", ["Reporter's husband and Reporter refinanced the home."]),
    ("The letter I received was wrong.", ["Reporter received the letter."]),
    ("I have a debt that I already paid.", ["Reporter paid a debt."]),
    ("I went to the branch, it was closed.", ["Reporter went to the branch."]),
    ("I went online to check my balance.", ["Reporter went online."]),
    ("I turned in both keys.", ["Reporter turned in both keys."]),
    ("Ive disputed two accounts with the bureau.", ["Reporter disputed two accounts with the bureau."]),
    ("The maintenance crew consulted with the tower.", ["The maintenance crew consulted with the tower."]),
    ("It is known as \" Acme ' ' now. I closed the account.", ["Reporter closed the account."]),
    ("There was a banner from \" MyScore '' at the site. I closed the account.",
     ["Reporter closed the account."]),
])
def test_organisations_records_and_attempts(text, expected):
    assert events(text) == expected
    assert unclear(text) == []


@pytest.mark.parametrize(("text", "expected"), [
    ("They changed the locks.", ['"They" changed the locks.']),
    ("We purchased a car.", ['"We" purchased a car.']),
    ("I sent them a letter.", ['Reporter sent "them" a letter.']),
    ("When I opened the door he pushed past me.", ['"He" pushed past Reporter.']),
    ("I filed a police report. They closed my account.", ['"They" closed Reporter\'s account.']),
    ("A man posed as the police. They closed my account.", ['"They" closed Reporter\'s account.']),
])
def test_an_unclear_person_is_quoted_and_kept_apart(text, expected):
    assert unclear(text) == expected
    assert not any('"' in event for event in events(text))


@pytest.mark.parametrize("text", [
    "They never changed the locks.",
    "He told me they changed the locks.",
    "They sent me.",
    "It ended.",
    "My business was no longer bringing in money.",
    "It looks like the account was opened.",
    "He hit me, she said.",
    "My account was closed, she claimed.",
    "The company took advantage of me.",
    "I tried to explain what happened.",
    "He tried to hit me.",
    "I never opened any letter I received.",
    "I have not given anyone my permission nor have I applied for any loans.",
    "They claim they re-opened the account.",
    "My account was hacked.",
    "My account was frauded of $900.",
    "I have been harmed by the bank.",
    "I have made numerous attempts with both M & I which is now BMO.",
])
def test_nothing_is_stated(text):
    assert events(text) == []
    assert unclear(text) == []


def test_what_was_damaged_is_not_the_narrator():
    text = "While I was flying the aircraft it lost power and was damaged during landing."
    assert events(text) == ["Reporter was flying the aircraft."]


def test_off_guard_is_not_a_guard():
    text = "He caught me off guard and I gave him my card number."
    assert not any("the guard" in e for e in [*events(text), *unclear(text)])


@pytest.mark.parametrize(("excerpt", "expected"), [
    ("The bank closed my account", True),
    ("They changed the locks", True),
    ("to call the branch", True),
    ("The bank closed my account and lied to me", False),
    ("They violated the law", False),
    ("Words from another story", False),
])
def test_an_excerpt_is_told_only_if_all_of_it_is_listed(excerpt, expected):
    text = ("The bank closed my account and lied to me. They changed the locks. "
            "They violated the law. I tried to call the branch.")
    told: list = []
    observed_events(text, NAMES, conjugate_past_tense, [], told)
    assert is_told(excerpt, told) is expected


@pytest.mark.parametrize(("text", "expected"), [
    ("Afterward I realized it was a scam and went to my bank and cancelled the card.",
     ["Reporter went to Reporter's bank.", "Reporter cancelled the card."]),
    ("I did buy a new car.", ["Reporter bought a new car."]),
    ("I moved to the front of the plane to observe the distance.", ["Reporter moved to the front of the plane."]),
    ("I called to ask what was going on.", ["Reporter called."]),
    ("The security inspection was completed.", ["The security inspection was completed."]),
    ("The fuel pump came out.", ["The fuel pump came out."]),
    ("The window cracked.", ["The window cracked."]),
    ("I got a bill with unknown and fraudulent charges.", ["Reporter got a bill with unknown charges."]),
])
def test_acts_in_harder_sentences(text, expected):
    assert events(text) == expected


@pytest.mark.parametrize(("text", "expected"), [
    ("Received a statement from the bank.", ["(No person named) received a statement from the bank."]),
    ("On Monday received a bill from the clinic.", ["(No person named) received a bill from the clinic."]),
    ("I disputed the charge and it was removed.", ['"It" was removed.']),
    ("I have sent this on several occasions.", ['Reporter sent "this" on several occasions.']),
])
def test_nobody_is_guessed(text, expected):
    assert unclear(text) == expected
    assert not any("No person" in e or '"' in e for e in events(text))


@pytest.mark.parametrize("text", [
    "Never received a bill.",
    "Refused to help me.",
    "Met by fire crews.",
    "Did I buy a car?",
    "I did not buy a car.",
    "The decision was made to leave.",
    "The incident came out of nowhere.",
    "It was determined that I was late.",
    "He told me it was late and went home.",
    "Used harassing and offensive language.",
    "I told him it was closed and that he had taken the key.",
    "My chances fell.",
])
def test_harder_sentences_that_state_nothing(text):
    assert events(text) == []
    assert unclear(text) == [] or text.startswith("He told me")


@pytest.mark.parametrize(("text", "expected"), [
    ("I consolidated all of my debt into a debt program.",
     ["Reporter consolidated all of Reporter's debt into a debt program."]),
    ("I returned a leased BMW I-28 to the local dealership.",
     ["Reporter returned a leased BMW to the local dealership."]),
    ("An account was removed by Equifax.", ["Equifax removed an account."]),
    ("$12,000 was taken.", ["$12,000 was taken."]),
    ("The credit was approved.", ["The credit was approved."]),
    ("I helped carry the box and opened the door.",
     ["Reporter helped carry the box.", "Reporter opened the door."]),
    ("The company took my car by mistake it was awful.", ["The company took Reporter's car by mistake."]),
    ("The officer instructed me to stop.", ["The officer instructed Reporter to stop."]),
    ("The rescue squad arrived at the jet.", ["The rescue squad arrived at the jet."]),
    ("Previously the case I opened was closed.", ["Reporter opened the case.", "The case was closed."]),
])
def test_acts_in_real_sentences(text, expected):
    assert sorted(events(text)) == sorted(expected)


def test_a_quoted_name_inside_an_object_is_left_out():
    assert unclear("We received a “SMOKE FWD LAV” warning message.") == ['"We" received a warning message.']


def test_refused_to_carry_it_and_left_are_two_acts():
    assert unclear("He refused to carry it and left.") == ['"He" refused to carry "it".', '"He" left.']


@pytest.mark.parametrize("text", [
    "I called for the checklist.",
    "The officer instructed me.",
    "It is reporting on my credit report which I have disputed.",
    "The company used unfair practices.",
])
def test_stubs_are_left_out(text):
    assert events(text) == []


def test_a_bracket_taken_for_the_subject_does_not_crash():
    text = "The non-alert, smoke/fire/fumes [checklist] was completed to the landing section."
    assert events(text) == []


@pytest.mark.parametrize("text", [
    "On XX/XX/2017 commerce bank sent me a letter.",
    "I was contacted by the agency and billed for the same account.",
])
def test_no_actor_is_made_up(text):
    found = events(text) + unclear(text)
    assert not any(line.startswith("(No person named)") or line.startswith("Reporter billed") for line in found)


@pytest.mark.parametrize("text", [
    "The bank dropped the ball.",
    "The team saved the day.",
    "The company made an error.",
])
def test_verdicts_are_left_out(text):
    assert events(text) == []


def test_an_act_ends_at_the_comma():
    assert events("After the aircraft rotated, the local team and I observed a truck.") == ["The aircraft rotated."]


def test_going_somewhere_without_a_subject():
    assert unclear("Went to the bank to get a stamp.") == ["(No person named) went to the bank."]
    assert unclear("On Monday received a bill.") == ["(No person named) received a bill."]
    assert unclear("On XX/XX/2016 received a bill.") == ["(No person named) received a bill."]


def test_the_controller_is_a_person():
    assert unclear("The controller cleared us for takeoff.") == ['The controller cleared "us" for takeoff.']
