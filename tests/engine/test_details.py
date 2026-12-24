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
from ntnrt.nlp import clean_report
from ntnrt.nlp.clean_report import DetailsLostError, clean_text

pytestmark = pytest.mark.integration

STORIES = yaml.safe_load(
    (Path(__file__).parents[2] / "data/narratives/narratives.yaml").read_text(encoding="utf-8")
)
TEXT = (
    "Officer Daniel Marsh, badge 4471, stopped me. Marsh is a thug and a liar. My friend Jamal Price filmed it. "
    "Call me at 937-555-0142."
)


@pytest.fixture(scope="module")
def engine():
    return Engine()


def _details(text):
    clean = clean_text(text, keep_details=True)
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


@pytest.mark.parametrize("story", STORIES, ids=lambda s: s["id"])
def test_report_and_details_give_the_narrative_back_and_the_report_alone_does_not(engine, story):
    report = engine.run(story["text"], Options(details="separate"))
    assert report.details.restore(report.source) == unicodedata.normalize("NFC", story["text"])

    printed = _all_output(report)
    joined = report.details.join(report.text)
    for detail in report.details.details:
        if detail.kind == "sentence" or detail.label == "Reporter":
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
        {"label": "[Badge 1]", "kind": "number", "said": ["4471"], "number_kind": "badge"},
        {"label": "[Phone 1]", "kind": "number", "said": ["937-555-0142"], "number_kind": "phone"},
    ]
    assert report.details.report_id == report.record.request_id
    # Never what somebody is accused of
    assert not re.search("thug|liar", report.details.to_json())


def test_inline_and_drop_make_no_details(engine):
    assert Options() == Options(details="inline") and Options().clean_report is False
    assert Options(clean_report=True) == Options(details="drop")
    assert Options(details="separate").clean_report is True

    inline = engine.run(TEXT)
    assert inline.details is None and "Marsh" in inline.text

    drop, separate = (engine.run(TEXT, Options(details=d)) for d in ("drop", "separate"))
    assert drop.details is None and drop.result.details is None
    assert drop.text == separate.text


def test_an_unknown_choice_is_an_error():
    with pytest.raises(ValueError, match="details"):
        Options(details="hidden")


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
