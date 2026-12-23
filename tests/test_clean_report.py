"""The clean report: no identifier may survive in any part of the result."""

import json
import re
from pathlib import Path

import pytest
import yaml

from nnrt.cli.main import PIPELINE_SETUPS, main
from nnrt.core.context import TransformRequest
from nnrt.core.engine import Engine
from nnrt.nlp import clean_report
from nnrt.nlp.clean_report import clean_text
from nnrt.output.structured import build_structured_output

pytestmark = pytest.mark.integration

STORY = (
    "Officer Greg Hanson, badge number 48213, stopped me on Mill Road on June 12th, 2025. "
    "Hanson grabbed my arm. My friend Jamal Price filmed it. I did not hit Officer Hanson. "
    'He yelled "Jamal, go home!" HANSON then pushed Price.'
)
IDENTIFIERS = re.compile(r"greg|hanson|jamal|\bprice\b|48213", re.IGNORECASE)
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
    assert "Person 2 (Reporter's friend)" in report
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
        # Two people must not become one
        ("Mr. Webb and Mrs. Webb argued. Mr. Webb left.",
         "Person 1 and Person 2 argued. Person 1 left."),
        ("Trooper Hale spoke while Mrs. Hale waited.", "Trooper 1 spoke while Person 2 waited."),
        ("Colin Marsh and Kevin Marsh came in. Marsh hit me.",
         "Person 1 and Person 2 came in. Person 1 or Person 2 hit me."),
        # Numbers and addresses
        ("His plate was KLM 4821.", "His plate was [removed]."),
        ("Call 555-123-4567 or 07700 900123.", "Call [removed] or [removed]."),
        ("Write to j.carter@example.com.", "Write to [removed]."),
        ("Case number 2025-00417 was closed.", "Case number [removed] was closed."),
        ("I live at 12 Mill Road.", "I live at [removed] Mill Road."),
        ("My social security number is 123-45-6789.", "My social security number is [removed]."),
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
    ],
)
def test_the_rest_is_left_alone(text):
    assert clean_text(text).labelled == text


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
    monkeypatch.setattr("sys.argv", ["nnrt", "transform", STORY, "--clean-report", *options])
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
