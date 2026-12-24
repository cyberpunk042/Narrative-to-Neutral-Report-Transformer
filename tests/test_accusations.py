"""Accusations: state the act, attribute the judgment, change nothing else."""

import pytest

from ntnrt.core.context import TransformRequest
from ntnrt.core.engine import Engine
from ntnrt.output.structured import build_structured_output
from ntnrt.pipelines import setup_default_pipeline

pytestmark = pytest.mark.integration


@pytest.fixture(scope="module")
def engine():
    eng = Engine()
    setup_default_pipeline(eng)
    return eng


def report(engine, text):
    return engine.transform(TransformRequest(text=text), "default").rendered_text


def narrative(text: str) -> str:
    return text.split("Review for accuracy.", 1)[1].replace("═", "").strip()


def observed(text: str) -> list[str]:
    if "OBSERVED EVENTS" not in text:
        return []
    section = text.split("OBSERVED EVENTS", 1)[1]
    lines = []
    for line in section.splitlines()[2:]:
        if line.startswith("  • "):
            lines.append(line[4:])
        elif line and not line.startswith(("ℹ️", " ")):
            break
    return lines


@pytest.mark.parametrize(
    ("text", "neutral", "listed"),
    [
        ("He falsely accused me of theft.", "He accused me of theft.", '"falsely" → (left out)'),
        ("I was illegally searched.", "I was searched.", '"illegally" → (left out)'),
        ("They murdered my brother.", "They killed my brother.", '"murdered" → "killed"'),
        ("He stole my phone.", "He took my phone.", '"stole" → "took"'),
        ("My phone was stolen.", "My phone was taken.", '"stolen" → "taken"'),
        ("The thief ran away.", "The individual ran away.", '"thief" → "individual"'),
    ],
)
def test_replaced_words_are_listed(engine, text, neutral, listed):
    result = report(engine, text)
    assert narrative(result) == neutral
    assert f"• {listed}" in result
    assert f"Reporter's sentence: {text}" in result


@pytest.mark.parametrize(
    ("text", "neutral"),
    [
        ("The officer lied to me.", "The officer allegedly lied to me."),
        ("He sexually assaulted her.", "He allegedly sexually assaulted her."),
        ("He planted drugs in my car.", "He allegedly planted drugs in my car."),
        ("They violated my rights.", "They allegedly violated my rights."),
        ("They abused their power.", "They allegedly abused their power."),
        ("He fabricated evidence.", "He allegedly fabricated evidence."),
        ("I was raped by Officer Smith.", "I was allegedly raped by Officer Smith."),
        ("It was a story fabricated to hurt me.", "It was a story allegedly fabricated to hurt me."),
        ("He is a liar.", "He is described as a liar."),
        ("It was an illegal search.", "It was an allegedly illegal search."),
        ("It was a false arrest.", "It was an allegedly false arrest."),
        ("He treated me unfairly.", "He treated me in a manner described as unfair."),
    ],
)
def test_accusations_are_attributed(engine, text, neutral):
    assert narrative(report(engine, text)) == neutral


@pytest.mark.parametrize(
    "text",
    [
        # Denials
        "I never attacked him.", "I never slammed him.", "He did not lie.", "He is not a liar.",
        # The narrator's own admissions
        "I lied to the officer.", "I stole the phone.", "I attacked him.", "I slammed him.",
        # Someone else's words, questions, conditions
        "He said I stole the phone.", "He said I attacked him.", "Did he lie to me?",
        "If he lied, I will sue.", "She told me they illegally searched the car.",
        # Nobody is accused
        "I was raped.", "He was charged with murder.",
        # Other meanings
        "He was lying on the ground.", "He framed the picture.", "He planted a tree.",
        "The car was manufactured in 2010.",
    ],
)
def test_left_as_written(engine, text):
    assert narrative(report(engine, text)) == text


@pytest.mark.parametrize(
    ("text", "events"),
    [
        ("I was falsely arrested.", ["Reporter was arrested."]),
        ("I was searched by Officer Smith.", ["Officer Smith searched Reporter."]),
        ("Officer Smith was hit by Marcus Johnson.", ["Marcus Johnson hit Officer Smith."]),
        ("Marcus Johnson was arrested.", ["Marcus Johnson was arrested."]),
        ("I lied to the officer.", ["Reporter lied to the officer."]),
        # Accusations are not observations
        ("I was raped by Officer Smith.", []),
        ("Officer Smith was robbed by Marcus Johnson.", []),
        ("Marcus Johnson robbed Officer Smith.", []),
        ("Officer Smith lied to me.", []),
    ],
)
def test_observed_events(engine, text, events):
    assert observed(report(engine, text)) == events


@pytest.mark.parametrize(
    ("text", "neutral"),
    [
        # Acts
        ("They covered it up.", "They allegedly covered it up."),
        ("She has been harassing me since January.",
         "She has been allegedly harassing me since January."),
        ("He set me up.", "He allegedly set me up."),
        ("He cheated my grandmother out of her savings.",
         "He allegedly cheated my grandmother out of her savings."),
        ("They retaliated against me.", "They allegedly retaliated against me."),
        ("He tampered with the evidence.", "He allegedly tampered with the evidence."),
        ("He helped cover up the crime.", "He allegedly helped cover up the alleged crime."),
        ("He threatened to kill me and stole my wallet.",
         "He threatened to kill me and took my wallet."),
        ("They have been stealing packages.", "They have been taking packages."),
        # Nouns
        ("This was murder.", "This was described as murder."),
        ("The murder of my brother was never investigated.",
         "The killing of my brother was never investigated."),
        ("It was a cover-up.", "It was described as a cover-up."),
        ("There was a conspiracy to silence me.",
         "There was an alleged conspiracy to silence me."),
        ("The abuse and harassment never stopped.",
         "The alleged abuse and harassment never stopped."),
        ("The fraud scheme cost me $500.", "The alleged fraud scheme cost me $500."),
        ("This was clearly racial profiling.", "This was described as racial profiling."),
        ("That is a lie.", "That is described as a lie."),
        ("He filed a false report.", "He filed an allegedly false report."),
        # People
        ("He is a racist.", "He is described as a racist."),
        ("He made a racist remark.", "He made a remark described as racist."),
        ("Officer Smith, a known abuser, came to my house.",
         "Officer Smith, described as a known abuser, came to my house."),
        # The narrator's claim, one clause down
        ("I found out that he had embezzled money.",
         "I found out that he had allegedly embezzled money."),
        ("It is clear that they conspired against me.",
         "It is clear that they allegedly conspired against me."),
        # The adjective used to disappear without a trace
        ("He used excessive force.", "He used force described as excessive."),
    ],
)
def test_more_accusations_are_attributed(engine, text, neutral):
    assert narrative(report(engine, text)) == neutral


@pytest.mark.parametrize(
    "text",
    [
        # Denied
        "It was not a cover-up.", "It was not racial profiling.", "It was not harassment.",
        "It was not police brutality.", "There was no cover-up.", "I did not see any harassment.",
        "There was no evidence of fraud.", "It is not clear that he lied.",
        "She proved that he did not lie.", "Nobody covered anything up.",
        # Asked, supposed, or said by someone else
        "Was it murder?", "If it was a cover-up, I want to know.", "I do not think it was murder.",
        "He said it was harassment.", "The police report calls it theft.", "She called him a racist.",
        "I do not know if he lied to me.",
        # Already a charge or a report
        "I was accused of theft.", "He was arrested for stealing.", "I reported the theft to the police.",
        "The murder trial starts in May.", "He works in the fraud department.",
        "He is a criminal lawyer.", "The crime scene was not secured.",
        # The narrator: harmed, or admitting it
        "I am a victim of domestic abuse.", "I felt harassed and humiliated.",
        "I hid the evidence.", "I threatened him and stole his wallet.",
        "I apologized for lying to him.", "I never made false statements.",
        # Other meanings
        "He covered up his badge.", "The nurse covered him up with a blanket.",
        "She set the baby up in the crib.", "He stalked off.", "He groomed his horse.",
        "The killer whale swam past.", "The movie was about a robbery.",
    ],
)
def test_no_accusation_is_left_as_written(engine, text):
    assert narrative(report(engine, text)) == text


@pytest.mark.parametrize(
    "text",
    ["The officers committed fraud and perjury.", "I was scammed by the seller.",
     "The principal covered up the whole incident.", "Officer Smith stalked Marcus Johnson."],
)
def test_more_accusations_are_not_observed(engine, text):
    assert observed(report(engine, text)) == []


def test_a_grave_word_is_listed_when_it_is_replaced(engine):
    result = report(engine, "The police brutality incident happened in May.")
    assert '"police brutality" → "police use of force"' in result


@pytest.mark.parametrize(
    ("text", "neutral"),
    [
        ("He betrayed me.", "He allegedly betrayed me."),
        ("I was misled by the manager.", "I was allegedly misled by the manager."),
        ("He pulled the wool over my eyes.", "He allegedly pulled the wool over my eyes."),
        ("It was sabotage.", "It was described as sabotage."),
        ("The bullying started in May.", "The alleged bullying started in May."),
        ("They were tyrants.", "They were described as tyrants."),
        ("Two swindlers came to my door.", "Two individuals came to my door."),
        ("The con men left in a van.", "The individuals left in a van."),
        ("The manager was vindictive.", "The manager was described as vindictive."),
        ("What he did was criminal.", "What he did was described as criminal."),
        ("An unethical doctor sold my records.", "A doctor described as unethical sold my records."),
        ("He is a very cruel man.", "He is a man described as very cruel."),
        ("He treated us cruelly.", "He treated us in a manner described as cruel."),
        ("The constant harassment made me ill.", "The alleged constant harassment made me ill."),
    ],
)
def test_words_from_the_list_are_attributed(engine, text, neutral):
    assert narrative(report(engine, text)) == neutral


@pytest.mark.parametrize(
    "text",
    [
        "I would never betray him.",
        "Did he betray me?",
        "If he deceived me, I want to know.",
        "My sister told me he swindled her.",
        "He is not a tyrant.",
        "I am not a bully.",
        "He called me a bully.",
        "Did he bully her?",
        "It was not kidnapping.",
        "He said I was criminal.",
        "He accused me of corruption.",
        "The corruption allegations were dropped.",
        "He was suspicious of me.",
    ],
)
def test_words_from_the_list_stay_and_are_not_listed(engine, text):
    result = report(engine, text)
    assert narrative(result) == text
    assert "PLEASE CHECK" not in result


@pytest.mark.parametrize(
    ("text", "words", "kind"),
    [
        ("The clerk concealed my papers.", "concealed", "accusation or judgment"),
        ("He is a killer.", "killer", "accusation or judgment"),
        ("He drove a stolen car.", "stolen", "accusation or judgment"),
        ("I was humiliated by the manager.", "humiliated", "accusation or judgment"),
        ("It was the most despicable thing anyone has done to me.", "despicable", "accusation or judgment"),
        ("She did it to punish me.", "to punish me", "motive or state of mind"),
        ("He knew I was innocent.", "knew", "motive or state of mind"),
        ("They were in on it together.", "in on it", "secret agreement"),
    ],
)
def test_doubtful_words_are_listed_as_written(engine, text, words, kind):
    result = report(engine, text)
    assert narrative(result) == text
    assert f'  • "{words}" ({kind})\n      Reporter\'s sentence: {text}' in result


@pytest.mark.parametrize(
    "text",
    [
        "I knew he was home.",
        "I was humiliated.",
        "I felt betrayed.",
        "I am not a killer.",
        "He said I was negligent.",
        "He was arrested for embezzlement.",
        "The guard held my arms behind my back.",
        "He leaned in to tell me something.",
        "The constant harassment made me ill.",
    ],
)
def test_no_doubt_about_harmless_or_attributed_words(engine, text):
    assert "PLEASE CHECK" not in report(engine, text)


def test_wording_to_check_is_in_the_json(engine):
    text = "The clerk concealed my papers."
    result = engine.transform(TransformRequest(text=text), "default")
    [entry] = build_structured_output(result, text).wording_to_check
    assert (entry.text, entry.kind, entry.sentence) == ("concealed", "accusation or judgment", text)


def test_judgments_are_not_observed(engine):
    text = "My landlord, Victor Crane, betrayed me. A very cruel and deceitful man pushed me. The con men left in a van."
    assert observed(report(engine, text)) == ["A man pushed Reporter.", "The individuals left in a van."]
