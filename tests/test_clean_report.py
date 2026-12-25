"""The clean report: no identifier may survive in any part of the result."""

import json
import random
import re
from pathlib import Path

import pytest
import yaml

from factualreport.details import Details
from ntnrt.cli.main import main
from ntnrt.core.context import TransformRequest
from ntnrt.core.engine import Engine
from ntnrt.nlp import clean_report
from ntnrt.nlp.clean_report import clean_text
from ntnrt.output.structured import build_structured_output
from ntnrt.pipelines import PIPELINE_SETUPS

pytestmark = pytest.mark.integration

STORY = (
    "Officer Greg Hanson, badge number 48213, stopped me on Mill Road on June 12th, 2025. "
    "Hanson grabbed my arm. My friend Jamal Price filmed it. I did not hit Officer Hanson. "
    'He yelled "Jamal, go home!" HANSON then pushed Price.'
)
# As a word of its own: the microseconds of a timestamp can hold these digits too
IDENTIFIERS = re.compile(r"greg|hanson|jamal|\bprice\b|\b48213\b", re.IGNORECASE)
STORIES = yaml.safe_load(
    (Path(__file__).parents[1] / "data/narratives/narratives.yaml").read_text(encoding="utf-8")
)


@pytest.fixture(scope="module")
def engine():
    eng = Engine()
    for setup in PIPELINE_SETUPS.values():
        setup(eng)
    return eng


@pytest.mark.parametrize("pipeline", list(PIPELINE_SETUPS))
def test_nothing_identifying_is_left_anywhere(engine, pipeline):
    result = engine.transform(TransformRequest(text=STORY, clean_report=True), pipeline)
    structured = build_structured_output(result, result.cleaned_input)
    everything = result.model_dump_json() + structured.model_dump_json()
    assert result.status.value == "success"
    assert not IDENTIFIERS.findall(everything)
    # The names the analysis worked with must not look like real people in the report
    stand_ins = clean_report._FIRST + clean_report._LAST + clean_report._MALE_FIRST
    assert not re.search(rf"\b({'|'.join(stand_ins)})\b", everything)
    assert result.rendered_text.startswith("CLEAN REPORT")


def test_the_choice_is_off_unless_asked_for(engine):
    result = engine.transform(TransformRequest(text=STORY))
    assert "Hanson" in result.rendered_text
    assert "CLEAN REPORT" not in result.rendered_text
    assert result.cleaned_input is None


def test_who_did_what_stays_clear(engine):
    report = engine.transform(TransformRequest(text=STORY, clean_report=True)).rendered_text
    assert "Officer 1 grabbed Reporter's arm." in report
    assert "I did not hit Officer 1." in report
    # Jamal Price filmed it: he is now marked as a witness (the "filmed it" fix),
    # so the party line carries the witness note too.
    assert "Person 2 (Reporter's friend" in report
    assert "June 12th, 2025" in report and "Mill Road" in report


def test_positions_match_the_cleaned_text(engine):
    text = "Officer Greg Hanson brutally slammed me. Jamal Price saw Hanson. The thug cop left."
    result = engine.transform(TransformRequest(text=text, clean_report=True))
    transforms = [(s, t) for s in result.segments for t in s.transforms]
    assert transforms
    for segment, transform in transforms:
        assert segment.text[transform.start_offset : transform.end_offset] == transform.original_text


@pytest.mark.parametrize("story", STORIES, ids=[s["id"] for s in STORIES])
def test_stories(engine, story):
    """No named person is left, and the report still finds the same number of events."""
    def events(report):
        section = report.split("OBSERVED EVENTS", 1)[-1].split("\nOBSERVED EVENTS")[0]
        return len(re.findall(r"^  • ", section, re.MULTILINE))

    plain = engine.transform(TransformRequest(text=story["text"])).rendered_text
    result = engine.transform(TransformRequest(text=story["text"], clean_report=True))
    titles = {"Officer", "Sergeant", "Nurse", "Constable", "Inspector", "Dr", "Mr", "Mrs", "Ms", "Reporter"}
    names = {
        word for party in story.get("parties", [])
        for word in re.findall(r"[A-Z][a-z]+", party.split("(")[0]) if word not in titles
    }
    left = [n for n in names if re.search(rf"\b{n}\b", result.model_dump_json())]
    assert not left
    assert events(result.rendered_text) >= events(plain)


@pytest.mark.parametrize(
    ("text", "clean"),
    [
        ("Officers Jenkins and Rodriguez came. Jenkins grabbed me.",
         "Officers 1 and 2 came. Officer 1 grabbed me."),
        ("My name is John Carter.", "My name is Reporter."),
        ("I'm Dr. Helen Voss and I treated him.", "I'm Reporter and I treated him."),
        ("Officer #4821 wrote the report.", "Officer 1 wrote the report."),
        ("Jamal's phone broke.", "Person 1's phone broke."),
        ("marcus johnson hit me and then sam ran away.", None),
        ("Sergeant O'Brien spoke with Marie-Claire Dubois and Juan de la Cruz.",
         "Sergeant 1 spoke with Person 2 and Person 3."),
        ("Then Priyanka ran away with Oluwaseun.", "Then Person 1 ran away with Person 2."),
        ("My boss Hendrik yelled at Yolanda and me.", "My boss Person 1 yelled at Person 2 and me."),
        ("Officer Park parked in the car park.", "Officer 1 parked in the car park."),
        ("Officer Greg Hanson and Jamal Price came.", "Officer 1 and Person 2 came."),
        # Names the language model takes for something else
        ("Someone named Kofi left a note for Ingrid.", "Someone named Person 1 left a note for Person 2."),
        ("I saw Harold near the door.", "I saw Person 1 near the door."),
        ("He told me that Beatriz had left.", "He told me that Person 1 had left."),
        ('"Joy, get back!" he shouted.', '"Person 1, get back!" he shouted.'),
        # Letters beyond A to Z
        ("My coworker René called Zoë.", "My coworker Person 1 called Person 2."),
        ("Officer Žižka grabbed Ayşe's phone. Žižka laughed.",
         "Officer 1 grabbed Person 2's phone. Officer 1 laughed."),
        ("I spoke to Łukasz Nguyễn and Əli.", "I spoke to Person 1 and Person 2."),
        # Names that are also ordinary words, months or places
        ("Rose handed me a rose.", "Person 1 handed me a rose."),
        ("Mark hit me. Mark my words.", "Person 1 hit me. Mark my words."),
        ("Then Will left. Will you help?", "Then Person 1 left. Will you help?"),
        ("I work with May. She pays in May.", "I work with Person 1. She pays in May."),
        ("I moved to Austin. Austin helped me.", "I moved to Austin. Person 1 helped me."),
        ("I am a Christian. Christian grabbed me.", "I am a Christian. Person 1 grabbed me."),
        # Everything in capitals, or every word
        ("OFFICER HANSON HIT ME ON THE STREET AND TOOK MY PHONE. MY FRIEND HAROLD CALLED THE STATION.",
         "Officer 1 HIT ME ON THE STREET AND TOOK MY PHONE. MY FRIEND Person 2 CALLED THE STATION."),
        ("The Officer Stopped My Car And Asked For My License And Harold Saw It.",
         "The Officer Stopped My Car And Asked For My License And Person 1 Saw It."),
        # The "B" of a room number is no initial
        ("I was in Room 4B. Nurse Kim came.", "I was in Room 4B. Nurse 1 came."),
        # Two people must not become one
        ("Mr. Webb and Mrs. Webb argued. Mr. Webb left.",
         "Person 1 and Person 2 argued. Person 1 left."),
        ("Trooper Hale spoke while Mrs. Hale waited.", "Trooper 1 spoke while Person 2 waited."),
        ("Colin Marsh and Kevin Marsh came in. Marsh hit me.",
         "Person 1 and Person 2 came in. Person 1 or Person 2 hit me."),
        # Surnames that are also ordinary words
        ("Officer Daniel Marsh came. Marsh is rude. Marsh and I spoke. Marsh gas is toxic.",
         "Officer 1 came. Officer 1 is rude. Officer 1 and I spoke. Marsh gas is toxic."),
        ("Officer Kim Banks came. Banks, still angry, left. Banks were closed.",
         "Officer 1 came. Officer 1, still angry, left. Banks were closed."),
        ("Officer Black hit me. Then Black left. A Black man saw it. He hates Black people.",
         "Officer 1 hit me. Then Officer 1 left. A Black man saw it. He hates Black people."),
        ("Officer Daniel White came. White hit me.", "Officer 1 came. Officer 1 hit me."),
        ("Officer Daniel Park hit me. I saw Park. We met in Hyde Park.", "Officer 1 hit me. I saw Officer 1. We met in Hyde Park."),
        ("Daniel Park hit me. Madison Park was closed.", "Person 1 hit me. Madison Park was closed."),
        ("Sergeant Paul Street and Officer Lee Church left.", "Sergeant 1 and Officer 2 left."),
        # Numbers and addresses
        ("His plate was KLM 4821.", "His plate was [Plate 1]."),
        ("Call 555-123-4567 or 07700 900123.", "Call [Phone 1] or [Phone 2]."),
        ("Write to j.carter@example.com.", "Write to [Email 1]."),
        ("Case number 2025-00417 was closed.", "Case number [Case 1] was closed."),
        ("I live at 12 Mill Road.", "I live at [House number 1] Mill Road."),
        ("My social security number is 123-45-6789.", "My social security number is [Social security 1]."),
    ],
)
def test_identifiers_are_replaced(text, clean):
    labelled = clean_text(text).labelled
    if clean is None:
        assert "marcus" not in labelled and "johnson" not in labelled
    else:
        assert labelled == clean


@pytest.mark.parametrize(
    "text",
    [
        "St. Mary's Hospital is near Baker Street. I like Honda cars.",
        "The Chicago Police Department and Harlow Printing did not answer.",
        'He shouted "Watch where you are going!" and ran.',
        "On Monday, January 5th, 2026 at 9:40 PM I paid $500 for 3 tickets.",
        "I am Catholic and I am American.",
        "Stop! Nobody came. Please help me.",
        "I called 911 from room 214.",
        "I grew up in Springfield and the officer from Denver drove me to Austin, Texas.",
        "Walmart called the police. The Uber was late. Facebook deleted the video.",
        "Pre-Operative Issues\nI was at the intersection of Main and Oak. Hey! What are you doing?",
        "My employee ID was gone, so I called the DMV on 5 May.",
        "Pain shot through my arm. Traffic stopped. Security arrived.",
    ],
)
def test_the_rest_is_left_alone(text):
    assert clean_text(text).labelled == text


def test_a_doubtful_word_is_kept_and_listed(engine):
    text = "I moved to Jordan. Skip told me to sit down. I met 王伟."
    assert clean_text(text).unsure == ["Jordan", "Skip", "王伟"]
    result = engine.transform(TransformRequest(text=text, clean_report=True))
    assert "could be names: Jordan, Skip, 王伟." in result.rendered_text
    assert any("Jordan, Skip" in d.message for d in result.diagnostics if d.code == "CLEAN_REPORT")
    # A word that was replaced everywhere must not come back through the list
    assert clean_text("Rose handed me a rose.").unsure == []


# Names from many countries, picked after the rules were written
ELSEWHERE = (
    "Aoife Bjørn Chiara Dragan Eszter Farid Gintaras Hiroshi Ifeoma Jiří Kwame Liên Mehmet Nkechi "
    "Oksana Paulína Quang Rūta Siobhán Tamar Ulrike Vasile Wojciech Xiomara Ylva Zanele Şebnem Đorđe"
).split()


@pytest.mark.parametrize("name", ELSEWHERE)
def test_names_from_elsewhere(name):
    text = f"I saw {name} near the door. {name}'s phone was gone. They took {name} away."
    assert name not in clean_text(text).labelled


def test_a_failure_never_returns_the_names(engine, monkeypatch):
    def fail(_):
        raise RuntimeError("Greg Hanson")

    monkeypatch.setattr(clean_report, "clean_text", fail)
    result = engine.transform(TransformRequest(text=STORY, clean_report=True))
    assert result.status.value == "error"
    assert not result.rendered_text
    assert not IDENTIFIERS.findall(result.model_dump_json())


@pytest.mark.parametrize("options", [[], ["--format", "json"], ["--format", "structured"], ["--raw"], ["--no-prose"]])
def test_command_line(options, capsys, monkeypatch):
    monkeypatch.setattr("sys.argv", ["ntnrt", "transform", STORY, "--clean-report", *options])
    assert main() == 0
    output = capsys.readouterr()
    assert "Officer 1" in output.out
    assert not IDENTIFIERS.findall(output.out + output.err)


@pytest.mark.parametrize("mode", ["prose", "structured", "raw"])
@pytest.mark.parametrize("path", ["/api/transform", "/api/transform-stream"])
def test_web_api(path, mode):
    pytest.importorskip("flask")
    from web import server

    body = {"text": STORY, "clean_report": True, "mode": mode, "log_level": "debug"}
    answer = server.app.test_client().post(path, json=body).get_data(as_text=True)
    assert "Officer 1" in answer
    assert not IDENTIFIERS.findall(answer)
    if path == "/api/transform":
        assert json.loads(answer)["metadata"]["clean_report"] is True


def test_a_word_that_stays_although_it_is_a_name_here_is_listed():
    assert clean_text("Officer Black hit me. I am Black.").unsure == ["Black"]
    assert clean_text("Officer Lee Rose came. Rose, stop!").unsure == ["Rose"]


@pytest.mark.parametrize(("text", "labelled"), [
    ("At 9:15 PM Officer Marsh hit me.", "At 9:15 PM Officer 1 hit me."),
    ("At Walmart Officer Marsh hit me.", "At Walmart Officer 1 hit me."),
    ("In Dayton, Ohio Daniel Marsh hit me.", "In Dayton, Ohio Person 1 hit me."),
    # A title whose first word is never a person: the name at the end is still found
    # (step 4 of the details milestone measured this miss on new text).
    ("I saw Library Supervisor Daniel Marsh leave.", "I saw Library Supervisor Person 1 leave."),
    ("A heavyset man introduced himself as Library Supervisor Daniel Marsh.",
     "A heavyset man introduced himself as Library Supervisor Person 1."),
])
def test_what_stands_before_a_name_stays(text, labelled):
    assert clean_text(text).labelled == labelled


@pytest.mark.parametrize(("text", "labelled"), [
    # The kind word far from the value (step 4 of the details milestone): the number
    # patterns used to need the kind word next to the value.
    ("My complaint reference number with the district is NBE-2023-0991.",
     "My complaint reference number with the district is [Complaint 1]."),
    ("Her employee ID at Dunphy Properties LLC is DPL-0088.",
     "Her employee ID at Dunphy Properties LLC is [Employee 1]."),
    ("My citation number SP-2022-11093 was issued.", "My citation number [Citation 1] was issued."),
    ("The order confirmation number is SQ-88201.", "The order confirmation number is [Confirmation 1]."),
])
def test_a_kind_word_far_from_the_number_still_labels_it(text, labelled):
    assert clean_text(text).labelled == labelled


@pytest.mark.parametrize("text", [
    "The report I read was 300 pages long.",
    "In the case my rent was 1200 dollars a month.",
    "The unit was built when it was 1998.",
    "The staff at the front said my room was 312.",
    "The ID I showed was 100% valid.",
    "The ticket was 250 dollars.",
    "I had to order 150 chairs.",
    "The staff said it was COVID-19.",
])
def test_an_amount_is_no_identifier(text):
    """"My rent was [Case 1] dollars" would hide what happened."""
    assert clean_text(text).labelled == text


@pytest.mark.parametrize(("text", "labelled"), [
    ("My employee number at the plant is 4471.", "My employee number at the plant is [Employee 1]."),
    ("My complaint with the city is OL-2023-0447.", "My complaint with the city is [Complaint 1]."),
    ("The staff said my reference number with the city is 123456.", "The staff said my reference number with the city is [Reference 1]."),
    ("Ticket 4471 was mine.", "Ticket [Ticket 1] was mine."),
])
def test_an_identifier_far_from_its_word(text, labelled):
    assert clean_text(text).labelled == labelled


@pytest.mark.parametrize(("text", "gone"), [
    ("Moss and Kowalski are liars. Angela Moss and Jan Kowalski came.", "Moss"),
    ("Dr. Harlan Steep came. Steep — a portly man — overruled her.", "Steep"),
])
def test_a_surname_that_is_also_a_word_at_the_start_of_a_sentence(text, gone):
    clean = clean_text(text)
    assert gone not in clean.labelled
    assert not clean.unsure


ALL_NAMED = dict.fromkeys(("person", "number", "organization", "place"), "separate")


@pytest.mark.parametrize(("text", "labelled"), [
    ("I called HomeNest's line. HomeNest Deliveries lied.", "I called Company 1's line. Company 1 lied."),
    ("UrgentCare Plus sent Daniel Price.", "Company 1 sent Person 1."),
    ("DeShawn McDonald and LaToya hit me.", "Person 1 and Person 2 hit me."),
    ("I wrote to the Newark Board of Education.", "I wrote to Organization 1."),
    ("I live at 1455 Lakewood Boulevard, Denver.", "I live at Place 1, Place 2."),
    ("We met in Charlotte, NC 28202. Charlotte pushed me.", "We met in Place 1. Person 1 pushed me."),
    ("I met Austin at 5 Elm Street, Austin said hello.", "I met Person 1 at Place 1, Person 1 said hello."),
])
def test_a_company_or_a_city_is_no_person(text, labelled):
    assert clean_text(text, ALL_NAMED, keep_details=True).labelled == labelled


def test_a_user_name_is_not_cut_in_two():
    """"QuickFlip" is no company inside "QuickFlip22"."""
    text = 'I sold it and the buyer — username "QuickFlip22" — received it, then opened a dispute claiming it never arrived.'
    assert "Company" not in clean_text(text, ALL_NAMED, keep_details=True).labelled


ALL_KINDS = dict.fromkeys(clean_report.KINDS, "separate")


@pytest.mark.parametrize(("text", "labelled"), [
    ('Her name tag said "Dolly" and she left.', 'Her name tag said "Person 1" and she left.'),
    ('A woman who everyone in the department calls "Quantum" left.', 'A woman who everyone in the department calls "Person 1" left.'),
    ('A man whom the other neighbors call "Brick," left.', 'A man whom the other neighbors call "Person 1," left.'),
    ('A man going by "Tank" left.', 'A man going by "Person 1" left.'),
    ('The buyer — username "QuickFlip22" — left. QuickFlip22 lied.', 'The buyer — username "Person 1" — left. Person 1 lied.'),
    ('His name tag read "Staff Only".', 'His name tag read "Staff Only".'),
    ('The manager who calls "Closing Time" every night left.', 'The manager who calls "Closing Time" every night left.'),
    ('My boss, who calls me "Lazy", left.', 'My boss, who calls me "Lazy", left.'),
])
def test_a_nickname_in_quotation_marks(text, labelled):
    assert clean_text(text).labelled == labelled


@pytest.mark.parametrize(("text", "labelled"), [
    ("My lease number with the landlord is GPM-4492.", "My lease number with the landlord is [Lease 1]."),
    ("My patient chart number is CGH-2024-8843.", "My patient chart number is [Chart 1]."),
    ("He gave his department number AW-2201.", "He gave his department number [Department 1]."),
    ("She gave me an employee badge number of 5512.", "She gave me an employee badge number of [Badge 1]."),
    ("I kept my case number with the shop, TZC-2024-7712.", "I kept my case number with the shop, [Case 1]."),
    ("My customer number was 150 dollars.", "My customer number was 150 dollars."),
    ("The loan of 12000 dollars and a case of 1200 bottles.", "The loan of 12000 dollars and a case of 1200 bottles."),
])
def test_more_kinds_of_numbers(text, labelled):
    assert clean_text(text).labelled == labelled


@pytest.mark.parametrize(("text", "labelled"), [
    # A person was lost in the name of the company
    ("Daniel Marsh of Brightwell Security came.", "Person 1 of Company 1 came."),
    ("Sal Moretti of Moretti & Sons Plumbing came. Sal lied.", "Person 1 of Company 1 came. Person 1 lied."),
    ("I spoke to Maintenance Manager Gerald Pike.", "I spoke to Maintenance Manager Person 1."),
    ("My landlord, Supervisor of Rentals Thomas Peck, lied.", "My landlord, Supervisor of Rentals Person 1, lied."),
    ("The store manager, Assistant Manager, left.", "The store manager, Assistant Manager, left."),
    ("I work for Hargis Trucking.", "I work for Company 1."),
    ("I drive a silver 2015 Kia Sedona.", "I drive Vehicle 1."),
    ("Kia Johnson hit me.", "Person 1 hit me."),
    ("On the corner of 5th and Main a car hit me.", "On the corner of Place 1 a car hit me."),
    ("I was lying with my eyes closed.", "I was lying with my eyes closed."),
    ("A nurse with a thick Southern accent left.", "A nurse with [Description 1] left."),
])
def test_who_and_what_is_a_person(text, labelled):
    assert clean_text(text, ALL_KINDS, keep_details=True).labelled == labelled


def _people(text):
    details = clean_text(text, {"person": "separate"}, keep_details=True).details
    return [set(d.said) for d in details.details]


@pytest.mark.parametrize(("text", "said"), [
    ('A classmate who goes by "Sparks," whose real name is Angela Drew, left.', {"Sparks", "Angela Drew"}),
    ('A guy who goes by "HonestTom" and whose real name appears to be Tom Whitfield left.', {"HonestTom", "Tom Whitfield"}),
    ('The seller goes by "DragonSlayer99" but his real name is listed on the receipt as Kevin Marsh.', {"DragonSlayer99", "Kevin Marsh"}),
    ('A man who goes by "Thunder" according to a name sticker — real name is Carl Biesiek.', {"Thunder", "Carl Biesiek"}),
    ('A man who goes by "Ravi" admitted it. Ravi\'s full name is Rajiv Mehta.', {"Ravi", "Rajiv Mehta"}),
    ('A guy who the super calls "Tiny," short for Antoine Wilcox.', {"Tiny", "Antoine Wilcox"}),
    ('A woman who goes by "Doc" (not actually a doctor), is named Shirley Tanaka.', {"Doc", "Shirley Tanaka"}),
    ('A man who goes by "The Drum," has been playing music. His name is Gregory Holt.', {"Drum", "Gregory Holt"}),
    ("Floyd Atcherson dumps debris. He's a man who goes by \"Dumps\" here.", {"Floyd Atcherson", "Dumps"}),
    ('My wife, Anna Smith, a.k.a. "Annie", left.', {"Anna Smith", "Annie"}),
    ('Officer Dwayne "Tank" Morris left. Tank and Morris are one.', {'Dwayne "Tank" Morris', "Tank", "Morris"}),
])
def test_a_name_and_its_nickname_are_one_person(text, said):
    assert _people(text) == [said]


@pytest.mark.parametrize("text", [
    'Robert Gill lives here. His brother, a man who goes by "Hammer," showed up.',
    'A woman who goes by "Sparks," and her brother, named Dan Marsh, left.',
    'A woman who goes by "Sparks" because of her brother, named Dan Marsh, left.',
    'The brother of Carl Biesiek, who goes by "Thunder", left.',
    'Carl Biesiek\'s friend, who goes by "Thunder", left.',
    'A man who goes by "Spike" hit a guard whose real name is Dan Marsh.',
    'A man who goes by "Spike" hit a guard. His name is Dan Marsh.',
    'A guard hit a man who goes by "Tiny." His name is Dan Marsh.',
    'A man who goes by "Spike" lied. His real name is not Dan Marsh.',
    'A man who goes by "Tank" left. Her name is Ann Marsh.',
    'Floyd Atcherson hit a guard. He\'s a man who goes by "Dumps".',
])
def test_two_people_stay_two(text):
    """One label for two people is the worse mistake: one gets the acts of the other."""
    assert len(_people(text)) == 2


@pytest.mark.parametrize(("said", "labelled"), [
    ("Officer Greg Hanson hit me.", "Officer 1 hit me."),
    ("I saw officer  Hanson, then OFFICER HANSON.", "I saw Officer 1, then Officer 1."),
    ("Officers Hanson and Price left.", "Officers 1 and 2 left."),
    ("The officer left. Hanson's car too.", "The officer left. Officer 1's car too."),
])
def test_the_title_goes_with_the_name(said, labelled):
    intro = "Officer Greg Hanson and Officer Dana Price came. "
    clean = clean_text(intro + said, {"person": "drop"})
    assert clean.labelled == "Officer 1 and Officer 2 came. " + labelled


@pytest.mark.parametrize(("said", "labelled"), [
    ("My parking permit NP-2024-0087 was ignored.", "My parking permit [Permit 1] was ignored."),
    ("The clerk's employee badge number 22 was old.", "The clerk's employee badge number [Badge 1] was old."),
    ("His badge or vest number is 114.", "His badge or vest number is [Badge 1]."),
    ("Her appointment slip number is CGH-PA-55201.", "Her appointment slip number is [Appointment 1]."),
    ("The billing dispute number for me is SLD-24-0998.", "The billing dispute number for me is [Dispute 1]."),
    ("I have the school ID number, 11-099821, here.", "I have the school ID number, [ID 1], here."),
    ("My case number with St. Mary's is SM-PR-23-0844.", "My case number with St. Mary's is [Case 1]."),
])
def test_numbers_the_third_set_showed(said, labelled):
    assert clean_text(said, {"number": "drop"}).labelled == labelled


@pytest.mark.parametrize("text", [
    "He showed me badge number 22 times.",
    "The staff number is 40 people now.",
    "Badge number 3 of the list was wrong.",
    "My case number was lost. The bus was BX-2024-11.",
])
def test_these_are_no_identifying_numbers(text):
    assert clean_text(text, {"number": "drop"}).labelled == text


@pytest.mark.parametrize(("text", "labelled"), [
    ("A tall man who goes by Coach says so. Later Coach left. The coach lied.",
     "A tall man who goes by Person 1 says so. Later Person 1 left. The coach lied."),
    ('A man who goes by "Captain" hit me. Captain Doris Wen came.', 'A man who goes by "Person 1" hit me. Captain 2 came.'),
    ("He went by Coach Miller. Coach Miller hit me.", "He went by Coach 1. Coach 1 hit me."),
])
def test_a_title_can_be_a_nickname(text, labelled):
    assert clean_text(text, {"person": "drop"}).labelled == labelled


def test_renovations_is_a_company():
    details = clean_text("I hired Renwick Home Renovations. Renwick never came.", {"organization": "separate"}, keep_details=True).details
    assert [(d.label, d.kind) for d in details.details] == [("Company 1", "organization")]


_ALL_KINDS = (
    "Officer Daniel Marsh, badge 4471, a tall man with a beard, stopped my red 2019 Ford Mustang near 118 Elm Street, "
    "Apt 4B, in Dayton on March 3, 2025 at 9:15 PM. April left Miami Valley Hospital in May 2024. In June it rained. "
    "Brightwell Logistics is at 22 Oak Road. My case number is 25-00817."
)


def test_every_mix_of_choices_gives_the_narrative_back():
    chosen = random.Random(1)
    alone = [{kind: choice} for kind in clean_report.KINDS for choice in ("separate", "drop")]
    mixes = [{kind: chosen.choice(clean_report.CHOICES) for kind in clean_report.KINDS} for _ in range(60)]
    for choices in alone + mixes:
        clean = clean_text(_ALL_KINDS, choices, keep_details=True)
        spans = [(m.start, m.end) for m in clean.details.mentions]
        assert all(a[1] <= b[0] for a, b in zip(spans, spans[1:], strict=False)), choices
        if "drop" not in choices.values():
            assert Details.from_result("x", clean.details).restore(clean.labelled) == _ALL_KINDS, choices


@pytest.mark.parametrize("choice", ["separate", "drop"])
def test_a_house_number_can_go_while_the_street_stays(choice):
    clean = clean_text("I live at 118 Elm Street in Dayton.", {"number": choice}, keep_details=True)
    assert clean.labelled == "I live at [House number 1] Elm Street in Dayton."
    said = {d.label: d.said for d in clean.details.details}
    assert said["Place 1"] == ("Elm Street",)
    assert ("118" in str(said)) == (choice == "separate")


def test_a_date_does_not_move_to_the_month_somebody_is_named_after():
    text = "April left in May 2024. March 3 was cold."
    assert clean_text(text, {"date": "separate"}, keep_details=True).labelled == "April left in [Date 1]. [Date 2] was cold."


@pytest.mark.parametrize(("text", "labelled"), [
    ("My landlord is Frank Osera. They sent an inspector. Frank Osera is a thief.",
     "My landlord is Person 1. They sent an inspector. Person 1 is a thief."),
    ("I paid the principal. There is more.", "I paid the principal. There is more."),
    ("I saw Dr. Prescott and Sgt. O'Neil.", "I saw Doctor 1 and Sergeant 2."),
])
def test_a_title_ends_with_its_sentence(text, labelled):
    assert clean_text(text).labelled == labelled


@pytest.mark.parametrize(("text", "labelled"), [
    ('A petite woman with long red hair that neighbors call "Fireball," laughed. Fireball left.',
     'A petite woman with long red hair that neighbors call "Person 1," laughed. Person 1 left.'),
    ('A woman with glasses everyone in the class calls "Bookworm," told me.',
     'A woman with glasses everyone in the class calls "Person 1," told me.'),
    ('A short guy everyone calls "Brick" came, and Brick is rude. I threw a brick.',
     'A short guy everyone calls "Person 1" came, and Person 1 is rude. I threw a brick.'),
])
def test_what_many_call_somebody_is_a_nickname(text, labelled):
    assert clean_text(text).labelled == labelled


@pytest.mark.parametrize("text", [
    'A guard stood in a room that guards call "Paradise".',
    'A nurse, who said she would call "Security", left.',
    "Her officer ID is on the form.",
    "It went to 600 Block, Pine Avenue.",
    "My case number in the years, 2019-2024, was lost.",
])
def test_these_are_no_people_and_no_numbers(text):
    assert clean_text(text).labelled == text


def test_numbers_the_fourth_set_showed():
    text = "The student number, 2024-0387. Appeal number PPA-2024-12045. A confirmation number for cancellation: FB-CXL-2024-0099."
    assert clean_text(text).labelled == (
        "The student number, [Student 1]. Appeal number [Appeal 1]. A confirmation number for cancellation: [Confirmation 1]."
    )


def test_a_company_can_lose_its_last_word():
    text = "Lone Star Towing took my car. I called Lone Star at noon."
    assert clean_text(text, {"organization": "separate", "person": "separate"}).labelled == "Company 1 took my car. I called Company 1 at noon."
