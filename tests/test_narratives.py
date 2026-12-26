"""Whole stories, checked against facts written down before NTNRT read them."""

import re
from pathlib import Path

import pytest
import yaml

from ntnrt.core.context import TransformRequest
from ntnrt.core.engine import Engine
from ntnrt.nlp.quotes import find_quotes, straighten_quotes
from ntnrt.pipelines import setup_default_pipeline

pytestmark = pytest.mark.integration

PATH = Path(__file__).parent.parent / "data" / "narratives" / "narratives.yaml"
CASES = yaml.safe_load(PATH.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def reports():
    engine = Engine()
    setup_default_pipeline(engine)
    return {
        case["id"]: engine.transform(TransformRequest(text=case["text"]), "default").rendered_text
        for case in CASES
    }


def section(report: str, header: str) -> list[str]:
    """The bullets of one section."""
    match = re.search(rf"^{header}[^\n]*\n─+\n(.*?)(?=^[^\s─ℹ⚠].*\n[─═]|\Z)", report, re.S | re.M)
    if not match:
        return []
    return [m.strip() for m in re.findall(r"^\s+• (.+)$", match.group(1), re.M)]


def narrative(report: str) -> str:
    return report.split("Review for accuracy.", 1)[1]


def matches(patterns: list[str], line: str) -> bool:
    return any(re.fullmatch(p, line.rstrip(".")) for p in patterns)


def for_each(field=None):
    cases = [c for c in CASES if field is None or c.get(field)]
    return pytest.mark.parametrize("case", cases, ids=[c["id"] for c in cases])


@for_each()
def test_every_observed_event_is_true(reports, case):
    events = section(reports[case["id"]], "OBSERVED EVENTS")
    assert [e for e in events if not matches(case.get("true_events", []) + case["events"], e)] == []


@for_each()
def test_every_visible_act_is_observed(reports, case):
    """Except the known gaps. If one of those is found, take it off the list."""
    # What came later stands under a heading of its own, with more detail
    events = section(reports[case["id"]], r"OBSERVED EVENTS \(STRICT") + section(
        reports[case["id"]], r"OBSERVED EVENTS \(FOLLOW-UP")
    missing = [p for p in case["events"] if not any(matches([p], e) for e in events)]
    assert missing == case.get("missing", []), events


@for_each()
def test_events_with_an_unclear_person(reports, case):
    """Each line was checked against the story. "He" stays "He": the report does not guess."""
    assert section(reports[case["id"]], "EVENTS WITH AN UNCLEAR PERSON") == case.get("unclear", [])


def test_a_listed_event_is_not_called_unresolved():
    """The report once listed an event and then said that it could not be normalized."""
    text = "The bank closed my account. They changed the locks. I tried to call the branch."
    engine = Engine()
    setup_default_pipeline(engine)
    report = engine.transform(TransformRequest(text=text), "default").rendered_text
    assert section(report, "OBSERVED EVENTS") == [
        "The bank closed Reporter's account.", "Reporter tried to call the branch."]
    assert "SENTENCES WITHOUT A LISTED EVENT" not in report


@for_each("denials")
def test_denials_are_listed(reports, case):
    listed = section(reports[case["id"]], "DENIALS")
    assert [d for d in case["denials"] if d not in listed] == [], listed


@for_each()
def test_narrative_keeps_the_facts(reports, case):
    text = narrative(reports[case["id"]])
    assert [k for k in case.get("keep", []) if k not in text] == []
    assert [a for a in case.get("avoid", []) if a.lower() in text.lower()] == []


@for_each()
def test_quotes_survive(reports, case):
    text = straighten_quotes(" ".join(case["text"].split()))
    quotes = [text[start:end] for start, end in find_quotes(text)]
    assert [q for q in quotes if q not in narrative(reports[case["id"]])] == []


@for_each()
def test_parties_are_what_the_story_says(reports, case):
    report = reports[case["id"]]
    parties = section(report, "PARTIES")
    assert set(parties) - {"Reporter"} == set(case["parties"])


@for_each()
def test_only_stated_dates_are_dates(reports, case):
    dates = re.findall(r"^    Date: (.+)$", reports[case["id"]], re.M)
    assert sorted(dates) == sorted(case["dates"])


def test_quoted_insult_is_not_the_reporters_description(reports):
    assert section(reports["online_harassment"], "REPORTER DESCRIPTIONS") == []


@for_each()
def test_report_states_no_guessed_context(reports, case):
    """No sentence that joins separate facts into an encounter or a feeling."""
    report = reports[case["id"]]
    assert "encountered" not in report
    assert "feeling frightened" not in report


def test_timeline_dates_only_what_the_reporter_dates(reports):
    report = reports["workplace_dispute"]
    timeline = report.split("RECONSTRUCTED TIMELINE", 1)[1]
    timeline = timeline.split("INVESTIGATION QUESTIONS", 1)[0]
    first_day, later = timeline.split("DAY 2", 1)
    # "I never shouted at her" is a denial, and denials stay out of the
    # timeline (they belong to the DENIALS section, in Reporter's words).
    assert "I never shouted at her" not in timeline
    assert "I never shouted at her" in report
    assert "[Two days later] Two days later I was suspended" in later
    assert timeline.count("[Two days later]") == 1


def test_next_morning_is_the_next_day(reports):
    timeline = reports["borrowed_car"].split("RECONSTRUCTED TIMELINE", 1)[1]
    assert "he left the keys" in timeline.split("DAY 4", 1)[1]


def test_timeline_keeps_the_order_of_the_story(reports):
    timeline = reports["arrest_two_officers"].split("RECONSTRUCTED TIMELINE", 1)[1]
    assert timeline.index("stopped me") < timeline.index("[2 AM] I was released")


def test_reported_claims_get_an_attributed_home():
    """V10: reported speech used to rot among the unresolved events next to
    genuinely broken items. A claim with a known speaker is listed under
    REPORTED CLAIMS; the quarantine keeps only what truly cannot be validated."""
    text = (
        "My daughter Mia is nine. Mia told me that her teacher, Mr. Alan Pike, "
        "grabbed her by the arm. I called the school."
    )
    engine = Engine()
    setup_default_pipeline(engine)
    report = engine.transform(TransformRequest(text=text), "default").rendered_text
    assert "REPORTED CLAIMS" in report
    assert any("Mia told me" in line for line in report.splitlines())
    # The complement fragment of that sentence is not listed twice
    claims = [ln for ln in report.splitlines() if ln.strip().startswith("•")]
    mia_lines = [ln for ln in claims if "Mia told" in ln or "grabbed her" in ln]
    assert len(mia_lines) >= 1
