"""The report text must not change without a decision.

The Engine promises a process, not a quality: this test locks the *text* the
rules produce for every narrative, so a change in the rules, the passes, or the
renderer shows up here as a failing diff — not as a quietly different report.

When this test fails, the question is always: *did we mean to change the
report?* If yes, run with ``--update-golden`` and say why in the commit.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml

from factualreport import Engine, Options

ROOT = Path(__file__).parents[2]
NARRATIVES = ROOT / "data/narratives/narratives.yaml"
GOLDEN_DIR = Path(__file__).parent / "golden"
GOLDEN_FILE = GOLDEN_DIR / "report-text.json"

# A few narratives stand in for the whole set; the full set is the eval's job.
SAMPLE_IDS = [
    "workplace_dispute",
    "traffic_stop_mild",
    "medical_complaint",
    "arrest_two_officers",
    "protest_run_on",
    "housing_habitability",
]


def _load_narratives() -> list[dict]:
    return yaml.safe_load(NARRATIVES.read_text(encoding="utf-8"))


def _sample_stories() -> list[dict]:
    by_id = {s["id"]: s for s in _load_narratives()}
    return [by_id[sid] for sid in SAMPLE_IDS if sid in by_id]


def _run(engine: Engine, text: str, **opts) -> dict:
    """The report text plus the parts of the record that must stay stable."""
    report = engine.run(text, Options(**opts))
    record = json.loads(report.to_json())["record"]
    return {
        "text": report.text,
        "status": report.status.value if hasattr(report.status, "value") else str(report.status),
        "profile": record["options"]["profile"],
        "mode": record["options"]["mode"],
        "steps": record["steps"],
    }


@pytest.fixture(scope="module")
def engine() -> Engine:
    return Engine()


@pytest.fixture(scope="module")
def golden() -> dict:
    if not GOLDEN_FILE.exists():
        pytest.skip("No golden file yet; run with --update-golden to create it")
    return json.loads(GOLDEN_FILE.read_text(encoding="utf-8"))


@pytest.mark.golden
def test_report_text_matches_the_golden(engine, golden):
    """The rules' report text for the sample narratives must not drift."""
    drifts = []
    for story in _sample_stories():
        sid = story["id"]
        expected = golden.get(sid)
        if expected is None:
            drifts.append(f"{sid}: missing from golden")
            continue
        for label, opts in [
            ("default", {}),
            ("clean", {"clean_report": True}),
            ("structured", {"mode": "structured"}),
        ]:
            got = _run(engine, story["text"], **opts)
            want = expected.get(label)
            if want is None:
                drifts.append(f"{sid}/{label}: missing from golden")
                continue
            if got["text"] != want["text"]:
                drifts.append(f"{sid}/{label}: text differs")
            if got["status"] != want["status"]:
                drifts.append(f"{sid}/{label}: status {got['status']} != {want['status']}")
            if got["steps"] != want["steps"]:
                drifts.append(f"{sid}/{label}: steps {got['steps']} != {want['steps']}")
    assert not drifts, "Report text drifted from the golden file:\n" + "\n".join(drifts)


def test_update_golden(request):
    """--update-golden rewrites the golden file from the current engine."""
    if not request.config.option.update_golden:
        pytest.skip("--update-golden not passed")
    engine = Engine()
    out: dict[str, dict] = {}
    for story in _sample_stories():
        sid = story["id"]
        out[sid] = {
            "default": _run(engine, story["text"]),
            "clean": _run(engine, story["text"], clean_report=True),
            "structured": _run(engine, story["text"], mode="structured"),
        }
    GOLDEN_DIR.mkdir(parents=True, exist_ok=True)
    GOLDEN_FILE.write_text(json.dumps(out, indent=2, sort_keys=True) + "\n", encoding="utf-8")
