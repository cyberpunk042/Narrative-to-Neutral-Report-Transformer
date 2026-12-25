"""Tests for the platform web surface, first bit: read-only (SDD-001 B8).

Driven through Flask's test client against a temp store, so no server, no Redis
and no Engine are needed. The read-only guarantee — the first web surface
cannot change state — is asserted explicitly.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from factualexec.web import create_app


@pytest.fixture()
def app(tmp_path: Path) -> Any:
    config = tmp_path / "config.toml"
    config.write_text(
        f"[queue]\nworkers = 1\nredis_url = \"redis://127.0.0.1:1/0\"\n"
        f"[store]\ndata_dir = \"{tmp_path / 'data'}\"\n",
        encoding="utf-8",
    )
    application = create_app(config)
    yield application
    close = getattr(application, "_fr_close", None)
    if close is not None:
        close()


def test_index_serves_the_page(app: Any) -> None:
    response = app.test_client().get("/")
    assert response.status_code == 200
    assert b"FactualReport Platform" in response.data


def test_health_reports_redis_and_queued(app: Any) -> None:
    body = app.test_client().get("/api/health").get_json()
    assert "redis" in body
    assert "queued" in body
    assert body["queued"] == 0


def test_jobs_empty_then_seeded(app: Any, tmp_path: Path) -> None:
    client = app.test_client()
    assert client.get("/api/jobs").get_json()["jobs"] == []

    # Seed a job through a store over the same data_dir the app reads.
    from factualexec.store import JobStore

    data_dir = tmp_path / "data"
    store = JobStore(data_dir)
    store.create_job(
        job_id="job_web", request_id="r", text_fingerprint="sha256:x",
        options={"mode": "report"}, metadata={},
    )
    store.append_event("job_web", "stage", {"phase": "ntnrt", "stage": "segment",
                                            "index": 3, "total": 31, "elapsed_ms": 5})
    store.close()

    jobs = client.get("/api/jobs").get_json()["jobs"]
    assert len(jobs) == 1
    assert jobs[0]["job_id"] == "job_web"
    assert jobs[0]["status"] == "queued"


def test_job_detail_includes_events(app: Any, tmp_path: Path) -> None:
    client = app.test_client()
    from factualexec.store import JobStore

    store = JobStore(tmp_path / "data")
    store.create_job(
        job_id="job_d", request_id="r", text_fingerprint="sha256:x",
        options={}, metadata={},
    )
    store.append_event("job_d", "stage", {"index": 1, "total": 2, "stage": "normalize"})
    store.append_event("job_d", "stage", {"index": 2, "total": 2, "stage": "segment"})
    store.close()

    body = client.get("/api/jobs/job_d").get_json()
    assert body["job"]["job_id"] == "job_d"
    stages = [e for e in body["events"] if e["kind"] == "stage"]
    assert len(stages) == 2


def test_missing_job_is_404(app: Any) -> None:
    response = app.test_client().get("/api/jobs/does_not_exist")
    assert response.status_code == 404
    assert response.get_json()["job"] is None


def test_read_only_no_state_changing_routes(app: Any) -> None:
    """The first web bit must not be able to change state: only GET routes."""
    methods = {
        m
        for rule in app.url_map.iter_rules()
        for m in rule.methods
        if m not in ("HEAD", "OPTIONS")
    }
    assert methods == {"GET"}, f"web bit must be read-only, found: {methods}"


def test_jobs_limit_and_status_filter(app: Any, tmp_path: Path) -> None:
    from factualexec.store import JobStore

    store = JobStore(tmp_path / "data")
    for i, status in enumerate(("queued", "done", "done")):
        store.create_job(
            job_id=f"job_{i}", request_id=f"r{i}", text_fingerprint="x",
            options={}, metadata={},
        )
        if status != "queued":
            store.set_status(f"job_{i}", status)
    store.close()

    client = app.test_client()
    assert len(client.get("/api/jobs?limit=1").get_json()["jobs"]) == 1
    done = client.get("/api/jobs?status=done").get_json()["jobs"]
    assert len(done) == 2
    assert all(j["status"] == "done" for j in done)
