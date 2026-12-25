"""The API the web app relies on, held against its own promise (OpenAPI).

Reports are made by the real worker code with the real Engine; only the queue is
not needed for that.
"""

from __future__ import annotations

import json
import sys
from collections.abc import Iterator
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from jsonschema import Draft202012Validator

from factualexec.api_v1 import SCHEMA_FILE
from factualexec.config import load_config
from factualexec.queue import QueuedJob
from factualexec.store import JobStore
from factualexec.submit import details_path
from factualexec.web import create_app
from factualexec.worker import run_job

PROMISE = json.loads(SCHEMA_FILE.read_text(encoding="utf-8"))
SIGNED_IN = {"Authorization": "Bearer s3cret"}
TEXT = "Officer Greg Hanson, badge number 4821, grabbed me on Elm Street."


class Platform:
    """The web process, and a worker that runs one job when told to."""

    def __init__(self, folder: Path) -> None:
        file = folder / "config.toml"
        file.write_text(
            '[queue]\nredis_url = "redis://127.0.0.1:1/0"\n'
            f'[store]\ndata_dir = "{(folder / "data").as_posix()}"\n'
            '[auth]\nenabled = true\ntoken = "s3cret"\n',
            encoding="utf-8",
        )
        self.config = load_config(file)
        self.reports = folder / "data" / "reports"
        self.app = create_app(str(file))
        self.client = self.app.test_client()

    def get(self, path: str) -> Any:
        return self.client.get(f"/api/v1{path}", headers=SIGNED_IN)

    def submit(self, **body: Any) -> Any:
        return self.client.post("/api/v1/jobs", json=body, headers=SIGNED_IN)

    def work(self, job_id: str) -> str:
        store = JobStore(self.config.store.data_dir)
        queue: Any = SimpleNamespace(acknowledge=lambda _id: None)
        try:
            return run_job(store, queue, QueuedJob(job_id=job_id, stream_id="1-0"), "w",
                           self.config, self.reports)
        finally:
            store.close()


@pytest.fixture()
def platform(tmp_path: Path) -> Iterator[Platform]:
    made = Platform(tmp_path)
    yield made
    made.app._fr_close()


def fits(name: str, data: Any) -> None:
    Draft202012Validator({"$ref": f"#/components/schemas/{name}", **PROMISE}).validate(data)


def test_the_promise_names_exactly_the_routes_there_are(platform: Platform) -> None:
    there = {
        (rule.rule.replace("<", "{").replace(">", "}").removeprefix("/api/v1"), method.lower())
        for rule in platform.app.url_map.iter_rules() if rule.rule.startswith("/api/v1")
        for method in rule.methods - {"HEAD", "OPTIONS"}
    }
    assert there == {(path, method) for path, methods in PROMISE["paths"].items() for method in methods}


def test_every_route_needs_the_token(platform: Platform) -> None:
    for path, methods in PROMISE["paths"].items():
        for method in methods:
            answer = platform.client.open(f"/api/v1{path}".replace("{job_id}", "x"), method=method.upper())
            assert answer.status_code == 401, path
            fits("Error", answer.get_json())


def test_from_narrative_to_report_and_names(platform: Platform) -> None:
    submitted = platform.submit(text=TEXT, details="separate")
    assert submitted.status_code == 202
    fits("Submitted", submitted.get_json())
    job_id = submitted.get_json()["job_id"]
    waiting = platform.get(f"/jobs/{job_id}")
    fits("Job", waiting.get_json())
    assert platform.get(f"/jobs/{job_id}/report").status_code == 409

    assert platform.work(job_id) == "done"

    done = platform.get(f"/jobs/{job_id}")
    fits("Job", done.get_json())
    assert done.get_json()["status"] == "done"
    assert done.headers["Cache-Control"] == "no-store"
    report = platform.get(f"/jobs/{job_id}/report")
    assert "Officer 1 grabbed Reporter" in report.get_json()["text"]
    said = report.get_data(as_text=True) + done.get_data(as_text=True)
    assert "Hanson" not in said and "4821" not in said
    assert "input.txt" not in said and str(platform.reports) not in said
    names = platform.get(f"/jobs/{job_id}/details").get_json()
    assert {"Greg Hanson", "4821", "Elm Street"} <= {s for d in names["details"] for s in d["said"]}
    assert names["report_id"] == report.get_json()["record"]["request_id"]


def test_the_saved_report_does_not_say_where_the_narrative_is(platform: Platform) -> None:
    job_id = platform.submit(text=TEXT).get_json()["job_id"]
    platform.work(job_id)
    assert json.loads((platform.reports / f"{job_id}.json").read_text(encoding="utf-8"))["metadata"] == {}


@pytest.mark.skipif(sys.platform == "win32", reason="Windows has no such permissions")
def test_only_this_user_can_read_the_files(platform: Platform) -> None:
    job_id = platform.submit(text=TEXT, details="separate").get_json()["job_id"]
    platform.work(job_id)
    files = list(platform.reports.iterdir())
    assert len(files) == 3
    assert {file.stat().st_mode & 0o777 for file in files} == {0o600}


def test_without_separate_names_there_are_none(platform: Platform) -> None:
    job_id = platform.submit(text=TEXT, details="drop").get_json()["job_id"]
    platform.work(job_id)
    assert platform.get(f"/jobs/{job_id}/details").status_code == 410
    assert not details_path(platform.reports, job_id).exists()


def test_a_deleted_report_is_gone(platform: Platform) -> None:
    job_id = platform.submit(text=TEXT).get_json()["job_id"]
    platform.work(job_id)
    (platform.reports / f"{job_id}.json").unlink()
    answer = platform.get(f"/jobs/{job_id}/report")
    assert answer.status_code == 410
    fits("Error", answer.get_json())


@pytest.mark.parametrize(("body", "status", "code"), [
    ({}, 400, "bad_request"),
    ({"text": 3}, 400, "bad_request"),
    ({"text": TEXT, "profile": "/etc/passwd"}, 400, "bad_request"),
    ({"text": TEXT, "details": "sometimes"}, 400, "bad_option"),
    ({"text": TEXT, "details": 3}, 400, "bad_option"),
    ({"text": TEXT, "mode": ["report"]}, 400, "bad_option"),
])
def test_wrong_requests_are_refused(platform: Platform, body: dict[str, Any], status: int, code: str) -> None:
    answer = platform.submit(**body)
    assert (answer.status_code, answer.get_json()["error"]["code"]) == (status, code)


def test_a_text_the_engine_refuses_never_becomes_a_job(platform: Platform) -> None:
    for text in ("  ", "x" * 100_001, "Der Beamte hat mich am Montag auf der Strasse festgehalten und geschlagen."):
        answer = platform.submit(text=text)
        assert answer.status_code == 422, text[:20]
        fits("Error", answer.get_json())
    assert platform.get("/health").get_json()["queued"] == 0


def test_an_unknown_job_is_404(platform: Platform) -> None:
    for path in ("/jobs/x", "/jobs/x/report", "/jobs/x/details"):
        assert platform.get(path).get_json()["error"]["code"] == "no_job"


def test_the_log_tells_what_happened_but_not_where_or_what_was_written(platform: Platform) -> None:
    job_id = platform.submit(text=TEXT, details="separate").get_json()["job_id"]
    platform.work(job_id)
    answer = platform.get(f"/jobs/{job_id}/events")
    fits("Log", answer.get_json())
    events = answer.get_json()["events"]
    assert events[0]["kind"] == "submitted"
    assert [e["status"] for e in events if e["kind"] == "status"] == ["running", "done"]
    stages = [e for e in events if e["kind"] == "stage"]
    assert [e["index"] for e in stages] == list(range(1, stages[0]["total"] + 1))
    said = answer.get_data(as_text=True)
    assert "Hanson" not in said and str(platform.reports) not in said and "input.txt" not in said


def test_the_log_does_not_repeat_an_error(platform: Platform, monkeypatch: pytest.MonkeyPatch) -> None:
    """The text of an error can hold words of the narrative."""
    def broken(_worker_id: str) -> Any:
        raise RuntimeError("cannot read 'Hanson'")

    monkeypatch.setattr("factualexec.worker._engine_for", broken)
    job_id = platform.submit(text=TEXT).get_json()["job_id"]
    assert platform.work(job_id) == "failed"
    answer = platform.get(f"/jobs/{job_id}/events")
    assert answer.get_json()["events"][-1]["status"] == "failed"
    assert "Hanson" not in answer.get_data(as_text=True)


def test_the_writer_gets_the_text_back_as_it_was(platform: Platform) -> None:
    text = f"\n{TEXT}\r\n\n  He said \u201cstop\u201d.\n"
    job_id = platform.submit(text=text, details="separate").get_json()["job_id"]
    answer = platform.get(f"/jobs/{job_id}/text")
    fits("Text", answer.get_json())
    assert answer.get_json()["text"] == text
    (platform.reports / f"{job_id}.input.txt").unlink()
    gone = platform.get(f"/jobs/{job_id}/text")
    assert gone.status_code == 410
    fits("Error", gone.get_json())
