"""The detached part: with it the narrative comes back exactly, without it no name does."""

import json
import re
import unicodedata
from pathlib import Path

import pytest
import yaml

from factualreport import Details, Engine, Options
from factualreport.details import SCHEMA_FILE, schema
from ntnrt.cli.main import main
from ntnrt.core.excerpt import shorten
from ntnrt.nlp import clean_report, things
from ntnrt.nlp.clean_report import KINDS, DetailsLostError, clean_text

pytestmark = pytest.mark.integration

STORIES = yaml.safe_load(
    (Path(__file__).parents[2] / "data/narratives/narratives.yaml").read_text(encoding="utf-8")
)
ALL = dict.fromkeys(KINDS, "separate")
TEXT = (
    "Officer Daniel Marsh, badge 4471, stopped me. Marsh is a thug and a liar. My friend Jamal Price filmed it. "
    "Call me at 937-555-0142."
)


@pytest.fixture(scope="module")
def engine():
    return Engine()


def _details(text):
    clean = clean_text(text, ALL, keep_details=True)
    return clean.labelled, Details.from_result("r1", clean.details)


def _all_output(report):
    output = " ".join([
        report.text, report.to_json(), report.source, json.dumps(report.record.as_dict()),
        report.result.model_dump_json(), report.content.model_dump_json(), repr(report), repr(report.details),
        str(report.details),
    ])
    # The clock and the random id can contain the digits of a house number
    generated = r"\d{4}-\d\d-\d\d[T ]\d\d:\d\d:[\d.]+|\d+\.\d{2,}|[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}|_ms\W+\d+"
    return re.sub(generated, "", output)


@pytest.mark.parametrize("choice", ["separate", ALL], ids=["usual", "all"])
@pytest.mark.parametrize("story", STORIES, ids=lambda s: s["id"])
def test_report_and_details_give_the_narrative_back_and_the_report_alone_does_not(engine, story, choice):
    options = Options(details=choice)
    report = engine.run(story["text"], options)
    assert report.details.restore(report.source) == unicodedata.normalize("NFC", story["text"])

    printed = _all_output(report)
    joined = report.details.join(report.text)
    for detail in report.details.details:
        if options.detail_choices.get(detail.kind) != "separate" or detail.label == "Reporter":
            continue
        for said in detail.said:
            assert not re.search(rf"(?<!\w){re.escape(said)}(?!\w)", printed), detail.label
        if detail.label in report.text:
            assert max(detail.said, key=len) in joined


def test_what_a_detail_says(engine):
    report = engine.run(TEXT, Options(details="separate"))
    assert [d.model_dump(exclude_none=True) for d in report.details.details] == [
        {"label": "Officer 1", "kind": "person", "said": ["Daniel Marsh", "Marsh"], "title": "Officer"},
        {"label": "Person 2", "kind": "person", "said": ["Jamal Price"]},
        {"label": "[Badge 1]", "kind": "number", "said": ["4471"], "type": "badge", "of": "Officer 1"},
        {"label": "[Phone 1]", "kind": "number", "said": ["937-555-0142"], "type": "phone"},
    ]
    assert report.details.report_id == report.record.request_id
    # Never what somebody is accused of
    assert not re.search("thug|liar", report.details.to_json())


@pytest.mark.parametrize(("choices", "owner"), [
    ("separate", "Officer 1"),
    ({"number": "separate"}, "Officer 1"),
    ({"person": "separate"}, "Officer 1"),
    ({"person": "drop", "number": "separate"}, None),
])
def test_whose_badge_it_is(engine, choices, owner):
    report = engine.run("Officer Daniel Marsh and Officer Kim Cole came. Marsh, badge 4471, hit me.", Options(details=choices))
    badge = next(d for d in report.details.details if d.type == "badge")
    assert badge.of == owner


@pytest.mark.parametrize("choice", ["inline", "separate"])
@pytest.mark.parametrize("badge", [
    ", badge 4471,", ", badge #4471,", ", badge no. 4471,", ", Badge number 4471,", " (badge #4471)", " (#4471)",
    ", shield #4471,", ", shield no. 4471,", ", shield number 4471,",
])
def test_a_badge_in_any_words_hides_no_act(engine, badge, choice):
    """Read as a verb, "badge #" once swallowed the only act of the sentence."""
    report = engine.run(f"Sergeant Blake{badge} grabbed my arm.", Options(details=choice))
    who = "Sergeant Blake" if choice == "inline" else "Sergeant 1"
    assert f"• {who} grabbed Reporter's arm." in report.text
    assert [(e.actor_label, e.action_verb) for e in report.result.events] == [(who, "grab")]
    assert [e.badge_number for e in report.result.entities if e.label == who][0]


def test_one_person_has_one_label(engine):
    report = engine.run("Officer Daniel Marsh stopped me. Sergeant Marsh hit me.", Options(details="separate"))
    assert report.source == "Officer 1 stopped me. Officer 1 hit me."


def test_inline_and_drop_make_no_details(engine):
    assert Options() == Options(details="inline") and Options().clean_report is False
    assert Options(clean_report=True) == Options(details={"number": "drop", "person": "drop"})
    assert Options(details="separate").clean_report is True

    inline = engine.run(TEXT)
    assert inline.details is None and "Marsh" in inline.text

    names_only = engine.run("Officer Marsh hit me on Elm Street.", Options(clean_report=True))
    assert names_only.details is None and "Officer 1 hit me on Elm Street" in names_only.text

    drop, separate = (engine.run(TEXT, Options(details=d)) for d in ("drop", "separate"))
    assert drop.details is None and drop.result.details is None
    assert drop.text == separate.text


@pytest.mark.parametrize(("arguments", "problem"), [
    (["--details", "separate"], "needs --details-file"),
    (["--details", "drop", "--details-file", "d.json"], "no details to write"),
    (["--clean-report", "--details-file", "d.json"], "no details to write"),
    (["--details", "person=hide"], "person=hide"),
])
def test_the_command_line_never_loses_details_silently(tmp_path, monkeypatch, capsys, arguments, problem):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("sys.argv", ["ntnrt", "transform", TEXT, *arguments])
    assert main() == 1
    assert problem in capsys.readouterr().err and not list(tmp_path.iterdir())


@pytest.mark.parametrize("wrong", ["hidden", "person", "person=hidden", {"people": "drop"}, "separate,person=drop"])
def test_an_unknown_choice_is_an_error(wrong):
    with pytest.raises(ValueError, match="details"):
        Options(details=wrong)


def test_a_choice_for_each_kind(engine):
    text = "Officer Marsh, badge 4471, hit me at Lakeside Hospital on March 3, 2025."
    options = Options(details={"date": "separate", "person": "drop"})
    assert options == Options(details=" person=drop, date=separate ") and hash(options)
    assert options.details == "person=drop,date=separate"

    report = engine.run(text, options)
    assert "Officer 1, badge 4471, hit me at Lakeside Hospital on [Date 1]." in report.text
    # What was dropped is in no part; what stayed is listed
    assert "Marsh" not in report.details.to_json() + _all_output(report)
    assert [d.label for d in report.details.details] == ["[Badge 1]", "Hospital 1", "[Date 1]"]
    assert report.details.restore(report.source) == text.replace("Officer Marsh", "Officer 1")


def test_a_list_without_any_change_to_the_report(engine):
    only_listed = engine.run(TEXT, Options(details=dict.fromkeys(KINDS, "inline")))
    assert only_listed.text == engine.run(TEXT).text
    assert only_listed.details.details[0].said == ["Daniel Marsh", "Marsh"]
    assert only_listed.details.restore(only_listed.source) == TEXT


KIND_EXAMPLES = [
    ("A man they call Big Red pushed me.", "A man they call Person 1 pushed me."),
    ("The tall blond officer with a snake tattoo pushed me.", "The [Description 1] officer with [Description 2] pushed me."),
    ("He was a tall man, about 45 years old.", "He was a [Description 1] man, about [Description 2]."),
    ("My 14-year-old son was there.", "My [Description 1] son was there."),
    ("My account name is lenaruiz88.", "My account name is [Account 1]."),
    ("It happened at 118 Elm Street in Dayton, OH 45402.", "It happened at Place 1 in Place 2."),
    ("We moved to Springfield, Illinois. Springfield is cold.", "We moved to Place 1. Place 1 is cold."),
    ("I was in Rosie's Diner.", "I was in Restaurant 1."),
    ("I went to Miami Valley Hospital.", "I went to Hospital 1."),
    ("St. Mary's Hospital and Mount Sinai Hospital refused.", "Hospital 1 and Hospital 2 refused."),
    ("An officer of the Dayton Police Department came.", "An officer of Police department 1 came."),
    ("He teaches at Roosevelt High School.", "He teaches at School 1."),
    ("I work for Brightwell Logistics. Brightwell lied.", "I work for Company 1. Company 1 lied."),
    ("I was at Walmart.", "I was at Company 1."),
    ("On March 3, 2025 he hit me. March 3 was cold.", "On [Date 1] he hit me. [Date 1] was cold."),
    ("At 9:15 PM and at 9:15 p.m. he came.", "At [Time 1] and at [Time 1] he came."),
    ("Last Tuesday he left. In May he may come.", "Last [Weekday 1] he left. In [Date 1] he may come."),
    ("He drove a red 2019 Ford Mustang. The Mustang left.", "He drove Vehicle 1. Vehicle 1 left."),
    ("My case number is 25-00817.", "My case number is [Case 1]."),
    ("I pay Honda Finance for my Honda.", "I pay Company 1 for my Vehicle 1."),
    ("M & T Bank and U.S. Bank called. See page 2.", "Bank 1 and Bank 2 called. See page 2."),
    # What stands before a title or a name is no part of the name
    ("At 9:15 PM Officer Marsh hit me.", "At [Time 1] Officer 1 hit me."),
    ("At 9 PM Daniel Marsh hit me.", "At [Time 1] Person 1 hit me."),
    ("In 2025 Officer Marsh hit me.", "In [Date 1] Officer 1 hit me."),
    ("At Walmart Officer Marsh hit me.", "At Company 1 Officer 1 hit me."),
    ("In Dayton Officer Marsh hit me.", "In Place 1 Officer 1 hit me."),
    ("In Dayton, Ohio Daniel Marsh hit me.", "In Place 1 Person 1 hit me."),
    ("From his Honda Officer Marsh waved.", "From his Vehicle 1 Officer 1 waved."),
    # People, and words that name nothing in particular
    ("Paul Street hit me. Officer Daniel Church left.", "Person 1 hit me. Officer 2 left."),
    ("The Emergency Department called Human Resources.", "The Emergency Department called Human Resources."),
    ("I called the Police. Lincoln said no to a Lincoln.", None),
]


@pytest.mark.parametrize(("text", "labelled"), KIND_EXAMPLES)
def test_every_kind(text, labelled):
    clean, details = _details(text)
    assert details.restore(clean) == text
    if labelled:
        assert clean == labelled


def test_the_timeline_keeps_the_days_between_dates(engine):
    text = "On March 3, 2025 at 9:15 PM Officer Marsh hit me. On March 7th I called him. On 3/9/2025 he came back."
    report = engine.run(text, Options(details=ALL))
    assert re.findall("DAY [0-9]+", report.text) == re.findall("DAY [0-9]+", engine.run(text).text) != []
    assert "[[Date 1], [Time 1]]" in report.text
    assert not re.search(r"\b(?:19|20)\d\d\b|March|April", report.text)


@pytest.mark.parametrize("text", [
    "Dates 12/31/2024, 1/1/2025, 2025-01-02 and July 2025.", "Since 2019, since 1987, in March.", "At 11:59 PM, 12 AM, 12:01 am, noon.",
    "At 9:15, 21:15, 0930 hours and 25:99.", "On February 29, 2024 and 2/30/2024.", "From Monday to Sunday, on Mondays.",
])
def test_dates_come_back_exactly(text):
    clean, details = _details(text)
    assert details.restore(clean) == text


def test_no_name_reaches_the_log(engine, capfd, monkeypatch):
    from ntnrt.core.logging import configure_logging

    monkeypatch.delenv("NTNRT_LOG_LEVEL", raising=False)
    configure_logging(level="debug", force=True)
    try:
        engine.run(TEXT, Options(details="separate"))
    finally:
        configure_logging(level="silent", force=True)
    out = "".join(capfd.readouterr())
    assert out
    assert not re.search("marsh|jamal|badge 4471|937-555", out, re.IGNORECASE)


@pytest.mark.parametrize(
    ("text", "labelled"),
    [
        # The same number has the same label, also in another spelling
        # The narrator's own words in brackets
        ("Hospital 1 is not Mercy Hospital.", "Hospital 1 is not Hospital 2."),
        ("Badge 4471 came. Badge 4471 left. Badge 9912 stayed.", "Badge [Badge 1] came. Badge [Badge 1] left. Badge [Badge 2] stayed."),
        ("Call 937-555-0142 or (937) 555-0142.", "Call [Phone 1] or [Phone 1]."),
        # The narrator's own labels are somebody else
        ("Officer 1 came with Officer Daniel Marsh.", "Officer 1 came with Officer 2."),
        ("[Badge 1] is not badge 4471.", "[Badge 1] is not badge [Badge 2]."),
        ("Officer #4821 grabbed me.", "Officer 1 grabbed me."),
    ],
)
def test_labels(text, labelled):
    clean, details = _details(text)
    assert clean == labelled
    assert details.restore(clean) == text


@pytest.mark.parametrize(
    "text",
    [
        "Colin Marsh and Kevin Marsh came in. Marsh hit me.",      # "Person 1 or Person 2"
        "Officers Marsh and Hale left. MARSH! Hale's car was red.",
        "My name is Lena Ruiz. Lena cried. Mrs. Ruiz left.",
        "I saw it. L'agent Dupont m'a frappé deux fois au visage hier soir. Officer Hale left.",
        "Jose\u0301 Nu\u0301n\u0303ez cried.\n\n\tHe left.",
        "Officer #12 waved. Deputy #48213 did not.",
        "Report by Officer Daniel Marsh4e, x9Marsh2 and Marsh_.",  # A scanned page
        "The disrobing man met Officer Daniel Marsh.",             # "Robin" is a stand-in
        "Marsh Jessica\nMarsh Hale\nHale Jessica",
        "Nothing to replace here.",
        "",
    ],
)
def test_awkward_texts_come_back_exactly(text):
    clean, details = _details(text)
    assert details.restore(clean) == unicodedata.normalize("NFC", text)
    assert all(m.labels for m in details.mentions)


def test_a_sentence_in_another_language_is_a_detail():
    clean, details = _details("I saw it. L'agent Dupont m'a frappé deux fois au visage hier soir. He left.")
    assert "Dupont" not in clean
    [sentence] = [d for d in details.details if d.kind == "sentence"]
    assert "Dupont" in sentence.said[0]


def test_join(engine):
    _, details = _details("Officer Daniel Marsh, badge 4471, met Kim Hale. Marsh left.")
    assert details.join("Officer 1 hit Person 2. Officers 1 and 3 left. Badge [Badge 1].") == (
        "Officer Daniel Marsh hit Kim Hale. Officers 1 and 3 left. Badge 4471."
    )
    _, places = _details("The Mill Road Clinic is near Elm Street. I hit nobody.")
    assert places.join("I was at Clinic 1, near Place 1. Clinic 1 was closed. Clinic 12 too.") == (
        "I was at the Mill Road Clinic, near Elm Street. The Mill Road Clinic was closed. Clinic 12 too."
    )
    assert details.join("Officers 1 and 2 spoke. Sergeant 1 left. Officer 7 and [Badge 2] did not.") == (
        "Officers Daniel Marsh and Kim Hale spoke. Sergeant Daniel Marsh left. Officer 7 and [Badge 2] did not."
    )


def test_a_name_that_looks_like_a_label_is_not_joined_twice():
    details = Details(report_id="r", mentions=[], details=[
        {"label": "Person 1", "kind": "person", "said": ["Person 2"]},
        {"label": "Person 2", "kind": "person", "said": ["Kim Hale"]},
    ])
    assert details.join("Person 1 met Person 2.") == "Person 2 met Kim Hale."


def test_details_are_saved_and_read(engine):
    report = engine.run(TEXT, Options(details="separate"))
    saved = report.details.to_json()
    assert Details.from_json(saved) == report.details

    later = json.loads(saved) | {"details_version": "1.9", "new": 1}
    assert Details.from_json(json.dumps(later)).details == report.details.details
    for wrong in ("[]", "{}", json.dumps(later | {"details_version": "2.0"})):
        with pytest.raises(ValueError):
            Details.from_json(wrong)


def test_details_of_another_report_are_refused():
    _, details = _details(TEXT)
    with pytest.raises(ValueError, match="do not belong"):
        details.restore("Too short.")


def test_the_schema_file_fits_the_code():
    assert json.loads(SCHEMA_FILE.read_text(encoding="utf-8")) == schema()


CITIES = [
    "Boise", "Tulsa", "Fresno", "Omaha", "Tampa", "Toledo", "Memphis", "Tucson", "Raleigh", "Dayton", "Milwaukee",
    "Albuquerque", "Sacramento", "Pittsburgh", "Cincinnati", "Orlando", "Buffalo", "Anchorage", "Spokane", "Honolulu",
    "Indianapolis", "Louisville", "Baltimore",
]


def test_more_places_and_companies_than_there_are_invented_names(engine):
    """After ten cities the invented names get longer: "Denver", then "Denverton"."""
    streets = ["Birch", "Walnut", "Chestnut", "Spruce", "Willow", "Aspen", "Laurel", "Dogwood", "Hazel", "Locust", "Sequoia", "Redwood"]
    text = " ".join(
        [f"On Monday I drove to {city}. The office in {city} was closed." for city in CITIES]
        + [f"I walked down {street} Street. I called {street} Plumbing Inc. and nobody answered." for street in streets]
    )
    labelled, details = _details(text)
    assert details.restore(labelled) == text
    said = {word for d in details.details for word in d.said}
    assert set(CITIES) <= said and {f"{s} Street" for s in streets} <= said

    report = engine.run(text, Options(details=ALL))
    assert report.result.status.value == "success"
    printed = _all_output(report)
    assert not [name for name in [*CITIES, *streets] if name in printed]
    assert not [
        name for name in things._CITY_NAMES + things._STREET_NAMES + things._ORGANIZATION_NAMES if name in printed
    ]


def test_a_city_far_into_the_text_gets_its_label():
    """The place of a title is counted from the start of the narrative, not from the words before the name."""
    start = "I waited there for a long time and nobody came to the door to help me. " * 6
    text = f"{start}I live in Tulsa. Later I saw Officer Daniel Marsh, and again in Omaha."
    labelled, details = _details(text)
    assert "Tulsa" not in labelled and "Omaha" not in labelled and "Marsh" not in labelled
    assert details.restore(labelled) == text


def test_positions_follow_the_labels(engine):
    """Every sentence still stands where the result says it does."""
    result = engine.run(TEXT, Options(details="separate")).result
    assert len(result.segments) > 2
    for segment in result.segments:
        assert result.cleaned_input[segment.start_char : segment.end_char] == segment.text


def test_details_that_would_not_fit_are_never_returned(engine, monkeypatch):
    real = clean_report._mentions
    monkeypatch.setattr(clean_report, "_mentions", lambda *a: real(*a)[1:])
    with pytest.raises(DetailsLostError):
        clean_text(TEXT, keep_details=True)

    report = engine.run(TEXT, Options(details="separate"))
    assert report.details is None and report.result.status.value == "error"
    assert "Marsh" not in report.to_json()


def test_the_command_line_writes_two_files(tmp_path, capsys, monkeypatch):
    def run(*arguments):
        monkeypatch.setattr("sys.argv", ["ntnrt", *map(str, arguments)])
        return main()

    report, details = tmp_path / "report.json", tmp_path / "details.json"
    arguments = ["transform", TEXT, "--format", "result", "--output", report, "--details-file"]
    assert run(*arguments, report) == 1 and not report.exists()

    assert run(*arguments, details) == 0
    assert "Marsh" not in report.read_text(encoding="utf-8") + "".join(capsys.readouterr())
    saved = Details.from_json(details.read_text(encoding="utf-8"))
    data = json.loads(report.read_text(encoding="utf-8"))
    assert saved.report_id == data["record"]["request_id"]


@pytest.mark.parametrize(("text", "short"), [
    ("My doctor was Anand Rao yesterday", "My doctor was Anand..."), ("short", "short"), ("exactly twenty chars", "exactly twenty chars"),
    ("Donaudampfschifffahrtsgesellschaft", "..."), ("He came, and then he left", "He came, and then he..."), ("It was on October 2nd. Then", "It was on October..."),
])
def test_an_excerpt_ends_with_a_whole_word(text, short):
    assert shorten(text, 20) == short


def test_no_piece_of_a_name_used_for_the_analysis_is_printed(engine):
    text = "I went to Miami Valley Hospital, where Dr. Anand Rao treated my wrist after that night."
    report = engine.run(text, Options(details="drop"))
    assert not re.search(r"Doctor 1 [A-Z][a-z]*\.\.\.", report.to_json())
