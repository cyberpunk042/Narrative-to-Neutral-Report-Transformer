"""
Unit tests for p30_extract_identifiers pass.
"""

import json

import pytest

from ntnrt.core.context import TransformContext, TransformRequest
from ntnrt.ir.enums import IdentifierType
from ntnrt.ir.schema_v0_1 import Segment
from ntnrt.passes.p30_extract_identifiers import extract_identifiers

pytestmark = pytest.mark.unit


def _make_context(text: str) -> TransformContext:
    """Helper to create a context with a segment."""
    req = TransformRequest(text=text)
    ctx = TransformContext(request=req, raw_text=text)
    ctx.segments = [Segment(id="seg_1", text=text, start_char=0, end_char=len(text))]
    return ctx


class TestBadgeNumberExtraction:
    """Tests for badge number extraction."""

    def test_extracts_badge_number(self):
        """Verify badge numbers are extracted."""
        ctx = _make_context("Officer Badge #12345 approached me.")

        extract_identifiers(ctx)

        badge_ids = [i for i in ctx.identifiers if i.type == IdentifierType.BADGE_NUMBER]
        assert len(badge_ids) >= 1
        assert "12345" in badge_ids[0].value

    def test_extracts_badge_with_keyword(self):
        """Verify 'Badge number:' format works."""
        ctx = _make_context("Badge number: 98765 was recorded.")

        extract_identifiers(ctx)

        badge_ids = [i for i in ctx.identifiers if i.type == IdentifierType.BADGE_NUMBER]
        assert len(badge_ids) >= 1

    def test_extracts_unit_number(self):
        """Verify unit numbers are extracted as badge type."""
        ctx = _make_context("Unit #42 responded to the call.")

        extract_identifiers(ctx)

        badge_ids = [i for i in ctx.identifiers if i.type == IdentifierType.BADGE_NUMBER]
        assert len(badge_ids) >= 1


class TestTimeExtraction:
    """Tests for time extraction."""

    def test_extracts_time_with_am_pm(self):
        """Verify time with AM/PM is extracted."""
        ctx = _make_context("The incident occurred at 3:45 PM.")

        extract_identifiers(ctx)

        time_ids = [i for i in ctx.identifiers if i.type == IdentifierType.TIME]
        assert len(time_ids) >= 1
        assert "3:45" in time_ids[0].value

    def test_extracts_time_24h(self):
        """Verify 24-hour time format is extracted."""
        ctx = _make_context("At 14:30 we received the report.")

        extract_identifiers(ctx)

        time_ids = [i for i in ctx.identifiers if i.type == IdentifierType.TIME]
        assert len(time_ids) >= 1


class TestDateExtraction:
    """Tests for date extraction."""

    def test_extracts_slash_date(self):
        """Verify MM/DD/YYYY format is extracted."""
        ctx = _make_context("On 01/15/2026 at the location.")

        extract_identifiers(ctx)

        date_ids = [i for i in ctx.identifiers if i.type == IdentifierType.DATE]
        assert len(date_ids) >= 1
        assert "01/15/2026" in date_ids[0].value

    def test_extracts_text_date(self):
        """Verify 'January 15, 2026' format is extracted."""
        ctx = _make_context("On January 15, 2026 I was stopped.")

        extract_identifiers(ctx)

        date_ids = [i for i in ctx.identifiers if i.type == IdentifierType.DATE]
        assert len(date_ids) >= 1


class TestNameExtraction:
    """Tests for name extraction via NER."""

    def test_extracts_person_name(self):
        """Verify person names are extracted."""
        ctx = _make_context("Officer John Smith approached the vehicle.")

        extract_identifiers(ctx)

        name_ids = [i for i in ctx.identifiers if i.type == IdentifierType.NAME]
        assert len(name_ids) >= 1


class TestMultipleIdentifiers:
    """Tests for extracting multiple identifiers."""

    def test_extracts_multiple_types(self):
        """Verify multiple identifier types in one text."""
        ctx = _make_context(
            "On 01/15/2026 at 3:30 PM, Officer Badge #12345 stopped me."
        )

        extract_identifiers(ctx)

        # Should have date, time, and badge
        types = {i.type for i in ctx.identifiers}
        assert IdentifierType.DATE in types
        assert IdentifierType.TIME in types
        assert IdentifierType.BADGE_NUMBER in types


class TestEdgeCases:
    """Tests for edge cases."""

    def test_no_segments_adds_warning(self):
        """Verify missing segments produce warning."""
        req = TransformRequest(text="Hello")
        ctx = TransformContext(request=req, raw_text="Hello")
        ctx.segments = []  # No segments

        extract_identifiers(ctx)

        assert len(ctx.diagnostics) > 0
        assert ctx.diagnostics[0].code == "NO_SEGMENTS"

    def test_no_identifiers_in_simple_text(self):
        """Verify simple text without identifiers."""
        ctx = _make_context("Hello world.")

        extract_identifiers(ctx)

        # May have some NER false positives, but should be minimal
        assert len(ctx.identifiers) <= 2

    def test_adds_trace(self):
        """Verify trace entry is added."""
        ctx = _make_context("Badge #12345")

        extract_identifiers(ctx)

        trace_passes = [t.pass_name for t in ctx.trace]
        assert "p30_extract_identifiers" in trace_passes


def _found(text: str) -> dict[str, list[str]]:
    ctx = _make_context(text)
    extract_identifiers(ctx)
    found: dict[str, list[str]] = {}
    for i in ctx.identifiers:
        if i.type != IdentifierType.NAME:
            found.setdefault(i.label or i.type.value, []).append(i.value)
    return found


class TestNumbersAreWhatTheNarratorCallsThem:
    """A case number is no date, no license plate and no place."""

    @pytest.mark.parametrize(("text", "kind", "value"), [
        ("My complaint with the city is OL-2023-0447.", "complaint", "OL-2023-0447"),
        ("My case number is RIAG-2024-1220.", "case", "RIAG-2024-1220"),
        ("My employee number is PR-2204.", "employee_id", "PR-2204"),
        ("Her employee number is 773012.", "employee_id", "773012"),
        ("My order number is TD-44829.", "order", "TD-44829"),
        ("The tracking number is 1Z987-6543-2100.", "tracking", "1Z987-6543-2100"),
        ("Her badge number is NPD-2204.", "badge_number", "NPD-2204"),
        ("I drive a blue Honda with plate number KGR-4821.", "vehicle_plate", "KGR-4821"),
        ("A white van left, ABC-1234.", "vehicle_plate", "ABC-1234"),
    ])
    def test_the_kind_of_number(self, text, kind, value):
        assert _found(text) == {kind: [value]}

    @pytest.mark.parametrize("text", [
        "He claimed I was going 58 in a 45.",
        "My car is a 2016 blue Honda Civic.",
        "The boy is 15 years old.",
        "It went on for months.",
        "It took nearly 45 minutes.",
        "Call me at 862-555-0143.",
        "My parking permit NP-2024-0087 was ignored.",
        "He saw a white 2019 RAM 1500 with no plates.",
    ])
    def test_no_date_time_or_plate(self, text):
        assert not _found(text).keys() & {"date", "time", "vehicle_plate"}

    @pytest.mark.parametrize("date", [
        "March 5th", "January 5", "3/14/2024", "2025-08-14", "August 2023", "Friday",
    ])
    def test_dates_stay_dates(self, date):
        assert _found(f"He came back on {date}.") == {"date": [date]}

    def test_private_numbers_are_not_listed(self):
        assert _found("My social security number is 123-45-6789 and my account number is 99881234.") == {}


@pytest.mark.parametrize("details", [None, "separate"])
def test_the_report_names_the_kind_of_number(details):
    from factualreport import Engine, Options

    text = "On March 5th he hit me. My case number is RIAG-2024-1220. My employee number is PR-2204. Call me at 862-555-0143."
    report = Engine().run(text, Options(details=details) if details else Options()).text
    case, employee = ("[Case 1]", "[Employee 1]") if details else ("RIAG-2024-1220", "PR-2204")
    assert f"    Case number: {case}\n" in report
    assert f"    Employee Id: {employee}\n" in report
    assert [line for line in report.splitlines() if "Date:" in line] == ["    Date: March 5th"]


PHONES = [
    ("I called him at 937-555-0142.", "937-555-0142"),
    ("His cell is (614) 555-0289.", "(614) 555-0289"),
    ("Call the office at +1 614 555 0100.", "+1 614 555 0100"),
    ("My number is 07700 900123.", "07700 900123"),
    ("The office is at 614-555-0289 ext. 204.", "614-555-0289 ext. 204"),
    ("The hotline is 1-800-FLOWERS.", "1-800-FLOWERS"),
    ("He texted me from 6145550289 on Monday.", "6145550289"),
    ("I called Dr. Chen's desk at 555-0142.", "555-0142"),
    ("My number, 555-0142, was on the form.", "555-0142"),
]


@pytest.mark.parametrize(("text", "number"), PHONES)
def test_phone_numbers_are_listed_and_replaced(text, number):
    from factualreport import Engine, Options

    assert f"    Phone number: {number}\n" in Engine().run(text).text
    report = Engine().run(text, Options(details="separate")).text
    assert "    Phone number: [Phone 1]\n" in report and number not in report


@pytest.mark.parametrize("text", [
    "I called 911 and then 311.",
    "They texted me the tracking number 9400111899 on Monday.",
    "I called about order 555-1234 twice.",
    "I called and my case number is 555-1234.",
    "My account number is 1234567890, I called twice.",
    "I called at 9:30 and paid 1234567890 dollars.",
    "I called him from 200 3000 Elm Street.",
    "He called me during the school year 2023-2024.",
    "He called the store on 12-14-2023.",
])
def test_other_numbers_are_no_phone_numbers(text):
    from ntnrt.nlp.clean_report import find_numbers

    assert "phone" not in {kind for _, _, kind in find_numbers(text)}


@pytest.mark.parametrize("details", ["inline", "separate"])
def test_one_phone_number_in_two_ways_is_listed_once(details):
    from factualreport import Engine, Options

    text = "I called 937-555-0142. He hung up. I tried +1 (937) 555-0142 again. The office is at 614-555-0100."
    result = Engine().run(text, Options(details=details))
    first, other = ("937-555-0142", "614-555-0100") if details == "inline" else ("[Phone 1]", "[Phone 2]")
    assert f"    Phone number: {first}, {other}\n" in result.text
    items = [i for s in json.loads(result.to_json())["sections"] if s["id"] == "reference_data" for i in s["items"]]
    assert [(i["text"], i["said_in"]) for i in items if i["note"] == "Phone number"] == [(first, [1, 3]), (other, [4])]
