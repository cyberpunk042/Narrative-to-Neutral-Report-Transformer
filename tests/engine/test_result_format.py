"""The published result format: other programs rely on it."""

import json
from pathlib import Path

import pytest
import yaml
from jsonschema import Draft202012Validator

from factualreport import FORMAT_VERSION, Engine, Options, Result
from factualreport.ai import review
from factualreport.ai.review import ReviewResult
from factualreport.result import SCHEMA_FILE, schema
from ntnrt.ir.schema_v0_1 import ReportItem, ReportSection
from ntnrt.render.page import SECTIONS, Page, edit_sections
from ntnrt.render.structured_v2 import _shorten

ROOT = Path(__file__).parents[2]
SAVED = sorted((Path(__file__).parent / "saved").glob("result-*.json"))
TEXT = (
    "On March 3, 2024 Officer Greg Hanson brutally grabbed my arm. He said I pushed him. I did not hit him. "
    "The clerk stole my wallet. My sister Laura saw it. Hanson said \"Get out of the car.\""
)


@pytest.fixture(scope="module")
def engine():
    return Engine()


@pytest.fixture(scope="module")
def validator():
    published = json.loads(SCHEMA_FILE.read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(published)
    return Draft202012Validator(published)


def texts(report, section_id):
    return [i.text for s in report.data.sections if s.id == section_id for i in s.items]


def test_the_format_did_not_change():
    """If this fails: read the rules in factualreport/result.py and raise FORMAT_VERSION first."""
    assert schema() == json.loads(SCHEMA_FILE.read_text(encoding="utf-8"))


@pytest.mark.parametrize("options", [
    Options(), Options(mode="structured"), Options(mode="raw"), Options(clean_report=True),
], ids=["report", "structured", "raw", "clean"])
def test_results_follow_the_published_schema(engine, validator, options):
    narratives = yaml.safe_load((ROOT / "data/narratives/narratives.yaml").read_text(encoding="utf-8"))
    for text in ["", TEXT, *(n["text"] for n in narratives[::5])]:
        report = engine.run(text, options, metadata={"case": "A-17"})
        validator.validate(json.loads(report.to_json()))
        assert Result.from_json(report.to_json()) == report.data


def test_the_data_says_what_the_report_says(engine):
    for narrative in yaml.safe_load((ROOT / "data/narratives/narratives.yaml").read_text(encoding="utf-8")):
        report = engine.run(narrative["text"])
        for section in report.data.sections:
            assert section.title in report.text
            for item in section.items:
                shown = item.text in report.text or _shorten(item.text)[:60] in report.text
                assert shown, (section.id, item.text)


def test_observed_events_are_neutral_and_not_hearsay(engine):
    """NTNRT's working data lists "He said I pushed him" and "brutally grabbed" as observed."""
    observed = texts(engine.run(TEXT), "observed_events")
    assert "Officer Greg Hanson grabbed Reporter's arm." in observed
    assert not [t for t in observed if "pushed" in t or "brutally" in t or "stole" in t]


def test_what_the_items_hold(engine):
    items = {s.id: s.items for s in engine.run(TEXT).data.sections}
    assert [(i.text, i.group) for i in items["denials"]] == [("I did not hit him.", "about_reporter")]
    assert ("March 3, 2024", "date") in [(i.text, i.group) for i in items["reference_data"]]
    wording = items["original_wording"][0]
    assert (wording.text, wording.replacement) == ("stole", "took")
    assert wording.sentence == "The clerk stole my wallet."
    assert "stole" not in items["narrative"][0].text
    assert "brutally" not in items["narrative"][0].text


def test_an_event_says_which_sentence_tells_it(engine):
    text = "On March 3 2024 Officer Hanson brutally grabbed my arm. My sister saw it.  He took\nmy phone, badge 12."
    items = [i for s in engine.run(text).data.sections if s.id in ("observed_events", "unclear_events") for i in s.items]
    assert items
    for item in items:
        # Verbatim but for line breaks: the parser reads a changed text, which must not show
        assert item.sentence is None or item.sentence in " ".join(text.split())
    grabbed = next(i for i in items if "grabbed" in i.text)
    assert grabbed.sentence == "On March 3 2024 Officer Hanson brutally grabbed my arm."


def test_a_clean_report_stays_clean_as_data(engine):
    data = engine.run(TEXT, Options(clean_report=True)).to_json()
    assert not [name for name in ("Hanson", "Greg", "Laura") if name in data]


def test_a_model_does_not_change_the_sections(engine, monkeypatch):
    rules = engine.run(TEXT)
    monkeypatch.setattr(review, "review_report", lambda draft, provider, model: ReviewResult(
        enabled=True, provider="ollama", verdict="revised", proposed_completion=draft.replace("grabbed", "took"),
    ))
    finished = engine.run(TEXT, Options(ai_review="ollama"))
    assert finished.data.record.writing_models
    assert finished.data.sections == rules.data.sections


@pytest.mark.parametrize("path", SAVED, ids=lambda p: p.stem)
def test_saved_results_can_still_be_read(path, validator):
    """These files are never rewritten."""
    saved = path.read_text(encoding="utf-8")
    result = Result.from_json(saved)
    assert result.text and result.sections and result.record.rules.profile
    validator.validate(json.loads(saved))


def test_the_current_format_has_a_saved_result():
    assert f"result-{FORMAT_VERSION}" in [p.stem for p in SAVED]


def test_a_reader_accepts_what_a_later_minor_version_adds(engine, validator):
    data = json.loads(engine.run(TEXT).to_json())
    data |= {"format_version": "1.9", "added": 1}
    data["sections"][0]["added"] = data["sections"][0]["items"][0]["added"] = 1
    data["sections"].append({"id": "added_later", "title": "ADDED", "items": []})
    validator.validate(data)
    assert Result.from_json(json.dumps(data)).sections[-1].id == "added_later"


@pytest.mark.parametrize("data", ['{"format_version": "2.0"}', "{}", "[]", '{"format_version": 1}', "not json"])
def test_other_data_is_refused(data):
    with pytest.raises(ValueError):
        Result.from_json(data)


def test_only_described_sections_can_be_written():
    with pytest.raises(ValueError, match="Unknown section"):
        Page().section("something", "SOMETHING")
    assert all(SECTIONS.values())


def test_an_item_that_a_pass_removes_is_removed_from_the_data():
    section = ReportSection(id="inferences", title="REPORTER INFERENCES",
                            items=[ReportItem(text="a b"), ReportItem(text="cut off but"), ReportItem(text="c d")])
    edit_sections([section], lambda page: "\n".join(
        line.replace("a b", "a B") for line in page.split("\n") if not line.endswith("but")))
    assert [i.text for i in section.items] == ["a B", "c d"]
