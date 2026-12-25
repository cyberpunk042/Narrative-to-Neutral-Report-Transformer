"""Tests for the platform job store (SDD-001 B1)."""

from __future__ import annotations

import pytest

from factualexec.store import JobStore, StoreError


@pytest.fixture()
def store(tmp_path) -> JobStore:
    s = JobStore(tmp_path)
    yield s
    s.close()


def _make(store: JobStore, job_id: str = "job_1", **kwargs) -> None:
    store.create_job(
        job_id=job_id,
        request_id=kwargs.pop("request_id", f"req_{job_id}"),
        text_fingerprint="sha256:abc",
        options={"mode": "report"},
        metadata=kwargs.pop("metadata", None),
        submitted_by=kwargs.pop("submitted_by", "cli"),
        code_fingerprint=kwargs.pop("code_fingerprint", "sha256:code"),
    )


def test_create_and_get(store: JobStore) -> None:
    _make(store, metadata={"case": "123"})
    job = store.get_job("job_1")
    assert job is not None
    assert job.status == "queued"
    assert job.options == {"mode": "report"}
    assert job.metadata == {"case": "123"}
    assert job.code_fingerprint == 'sha256:code'
    assert not job.terminal


def test_duplicate_id_refused(store: JobStore) -> None:
    _make(store)
    with pytest.raises(StoreError, match="already exists"):
        _make(store)


def test_status_flow(store: JobStore) -> None:
    _make(store)
    store.set_status("job_1", "accepted")
    store.set_status("job_1", "running", started=True)
    job = store.set_status("job_1", "done", report_path="/r/1.json")
    assert job.status == "done"
    assert job.started_at is not None
    assert job.finished_at is not None
    assert job.report_path == "/r/1.json"
    assert job.terminal


def test_terminal_is_final(store: JobStore) -> None:
    _make(store)
    store.set_status("job_1", "refused")
    with pytest.raises(StoreError, match="cannot become"):
        store.set_status("job_1", "done")


def test_unknown_status_refused(store: JobStore) -> None:
    _make(store)
    with pytest.raises(StoreError, match="unknown status"):
        store.set_status("job_1", "exploded")


def test_cancel_non_terminal(store: JobStore) -> None:
    _make(store)
    job = store.cancel("job_1")
    assert job.status == "cancelled"
    # Cancelling a finished job is a no-op that returns it as is
    _make(store, job_id="job_2")
    store.set_status("job_2", "done")
    assert store.cancel("job_2").status == "done"


def test_missing_job(store: JobStore) -> None:
    assert store.get_job("nope") is None
    with pytest.raises(StoreError, match="no job"):
        store.set_status("nope", "running")
    with pytest.raises(StoreError, match="no job"):
        store.cancel("nope")


def test_list_jobs_newest_first(store: JobStore) -> None:
    for i in range(3):
        _make(store, job_id=f"job_{i}")
    jobs = store.list_jobs(limit=2)
    assert [j.job_id for j in jobs] == ["job_2", "job_1"]
    assert store.count_queued() == 3


def test_events_append_only_order(store: JobStore) -> None:
    _make(store)
    store.append_event("job_1", "stage", {"phase": "ntnrt", "stage": 3})
    store.append_event("job_1", "stage", {"phase": "ntnrt", "stage": 4})
    events = store.events("job_1")
    assert [e.kind for e in events] == ["submitted", "stage", "stage"]
    assert [e.data.get("stage") for e in events[1:]] == [3, 4]
    # after_seq pages forward
    rest = store.events("job_1", after_seq=events[1].seq)
    assert len(rest) == 1
    assert rest[0].data["stage"] == 4


def test_event_needs_a_job(store: JobStore) -> None:
    with pytest.raises(StoreError, match="no job"):
        store.append_event("ghost", "stage", {})


def test_pending_rebuild_lists_only_waiting(store: JobStore) -> None:
    _make(store, job_id="wait_1")
    _make(store, job_id="wait_2")
    _make(store, job_id="gone")
    store.set_status("gone", "running", started=True)
    assert store.pending_redis_rebuild() == ["wait_1", "wait_2"]


def test_survives_reopen(tmp_path) -> None:
    store = JobStore(tmp_path)
    _make(store)
    store.append_event("job_1", "llm", {"model": "x", "outcome": "ok"})
    store.close()
    reopened = JobStore(tmp_path)
    job = reopened.get_job("job_1")
    assert job is not None and job.status == "queued"
    kinds = [e.kind for e in reopened.events("job_1")]
    assert kinds == ["submitted", "llm"]
    reopened.close()


def test_newer_schema_refused(tmp_path) -> None:
    import sqlite3

    path = tmp_path / "jobs.sqlite"
    conn = sqlite3.connect(path)
    conn.execute("PRAGMA user_version = 99")
    conn.close()
    with pytest.raises(StoreError, match="newer platform"):
        JobStore(tmp_path)


def test_in_memory_store() -> None:
    store = JobStore(":memory:", path=":memory:")
    _make(store)
    assert store.get_job("job_1") is not None
    store.close()
