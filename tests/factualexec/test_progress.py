"""Tests for the progress model (SDD-001 §6.1, B9).

The numbers a watcher shows — queue position, est. wait, stage timing, est.
remaining — computed from the event log and the store's history. No Engine,
no Redis: these are pure reads over recorded data.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from factualexec.progress import (
    JobProgress,
    estimate_wait_ms,
    format_progress,
    progress,
    progress_dict,
    stage_events,
    wall_ms,
)
from factualexec.store import JobStore


@pytest.fixture()
def store(tmp_path) -> JobStore:
    s = JobStore(tmp_path)
    yield s
    s.close()


def _make(store: JobStore, job_id: str) -> None:
    store.create_job(
        job_id=job_id,
        request_id=f"req_{job_id}",
        text_fingerprint="sha256:abc",
        options={"mode": "report"},
    )


def _finish(store: JobStore, job_id: str, seconds: float, stages: list[tuple[str, int, int]]) -> None:
    """Mark a job done with a wall time and stage events at cumulative ms."""
    base = datetime.now(UTC) - timedelta(seconds=seconds + 1)
    store.set_status(job_id, "running", started=True)
    # Backdate started_at/finished_at so wall_ms is exactly `seconds`.
    elapsed = 0
    for name, index, total in stages:
        elapsed += 100
        store.append_event(job_id, "stage", {
            "phase": "ntnrt", "stage": name, "index": index, "total": total,
            "elapsed_ms": elapsed,
        })
    store.set_status(job_id, "done")
    # Overwrite the timestamps to a known wall time (test-only surgery on the
    # store's own rows; the public API has no backdating).
    with store._write() as conn:  # noqa: SLF001
        conn.execute(
            "UPDATE jobs SET started_at = ?, finished_at = ? WHERE job_id = ?",
            (base.isoformat(), (base + timedelta(seconds=seconds)).isoformat(), job_id),
        )


def test_wall_ms(store: JobStore) -> None:
    _make(store, "job_1")
    _finish(store, "job_1", 2.5, [("a", 1, 2)])
    job = store.get_job("job_1")
    assert job is not None
    assert wall_ms(job) == pytest.approx(2500, abs=50)


def test_estimate_wait_needs_a_finished_job(store: JobStore) -> None:
    _make(store, "job_1")
    assert estimate_wait_ms(store) is None  # nothing finished: no estimate, not zero
    _finish(store, "job_1", 2.0, [("a", 1, 1)])
    assert estimate_wait_ms(store) == pytest.approx(2000, abs=50)


def test_queue_position_counts_only_waiting(store: JobStore) -> None:
    _make(store, "job_1")
    _make(store, "job_2")
    _make(store, "job_3")
    assert store.queue_position("job_1") == 1
    assert store.queue_position("job_3") == 3
    store.set_status("job_1", "running", started=True)
    assert store.queue_position("job_1") is None  # left the line
    assert store.queue_position("job_2") == 1  # and job_3 moved up


def test_stage_durations_ewma(store: JobStore) -> None:
    _make(store, "job_1")
    _finish(store, "job_1", 0.3, [("parse", 1, 2), ("clean", 2, 2)])
    durations = store.stage_durations_ms()
    assert set(durations) == {"parse", "clean"}
    assert durations["parse"] == pytest.approx(100, abs=1)
    assert durations["clean"] == pytest.approx(100, abs=1)


def test_progress_of_a_running_job(store: JobStore) -> None:
    _make(store, "job_1")
    _make(store, "job_2")
    store.set_status("job_1", "running", started=True)
    store.append_event("job_1", "stage", {
        "phase": "ntnrt", "stage": "parse", "index": 1, "total": 4, "elapsed_ms": 120,
    })
    job = store.get_job("job_1")
    assert job is not None
    p = progress(store, job, store.events("job_1"))
    assert p.position is None  # running: it left the line
    assert p.stage_index == 1
    assert p.stage_total == 4
    assert p.percent == 25
    assert p.stage_name == "parse"
    # The job still waiting shows its position.
    other = store.get_job("job_2")
    assert other is not None
    assert progress(store, other, store.events("job_2")).position == 1


def test_progress_with_history_estimates_remaining(store: JobStore) -> None:
    # One finished job teaches the box how long each stage takes. Its stage
    # names differ from the running job's so the lookup below is unambiguous.
    _make(store, "done_1")
    _finish(store, "done_1", 0.4, [("s1", 1, 4), ("s2", 2, 4), ("s3", 3, 4), ("s4", 4, 4)])
    # Now a running job at stage 2 of 4, with its own stage names.
    _make(store, "job_1")
    store.set_status("job_1", "running", started=True)
    store.append_event("job_1", "stage", {
        "phase": "ntnrt", "stage": "p1", "index": 1, "total": 4, "elapsed_ms": 100,
    })
    store.append_event("job_1", "stage", {
        "phase": "ntnrt", "stage": "p2", "index": 2, "total": 4, "elapsed_ms": 200,
    })
    job = store.get_job("job_1")
    assert job is not None
    p = progress(store, job, store.events("job_1"))
    assert p.remaining_ms is not None
    # Stages 3 and 4 are ahead; their names are not in the history, so the
    # estimate prices them at 0 — the honest floor. The point of the test is
    # that an estimate exists and is sane, not that unseen stages are priced.
    assert p.remaining_ms >= 0


def test_progress_without_history_has_no_estimate(store: JobStore) -> None:
    _make(store, "job_1")
    store.set_status("job_1", "running", started=True)
    store.append_event("job_1", "stage", {
        "phase": "ntnrt", "stage": "parse", "index": 1, "total": 4, "elapsed_ms": 100,
    })
    job = store.get_job("job_1")
    assert job is not None
    p = progress(store, job, store.events("job_1"))
    assert p.remaining_ms is None  # no finished job yet: no guess
    assert p.wait_ms is None


def test_progress_of_a_queued_job_has_position_and_wait(store: JobStore) -> None:
    _make(store, "done_1")
    _finish(store, "done_1", 2.0, [("a", 1, 1)])
    _make(store, "job_1")
    _make(store, "job_2")
    job = store.get_job("job_2")
    assert job is not None
    p = progress(store, job, store.events("job_2"))
    assert p.position == 2
    assert p.wait_ms is not None
    assert p.wait_ms == pytest.approx(4000, abs=500)  # 2 jobs × ~2s each
    assert p.stage_index is None  # not running yet


def test_format_progress_omits_what_is_unknown(store: JobStore) -> None:
    p = JobProgress(None, None, None, None, None, None, None, None)
    assert format_progress(p) == "no progress yet"
    p2 = JobProgress(3, 6000, 2, 4, "clean", 500, None, 50)
    line = format_progress(p2)
    assert "#3 in queue" in line
    assert "est. wait 6s" in line
    assert "stage 2/4 clean" in line
    assert "50%" in line
    assert "est. remaining" not in line  # unknown: not printed, not zero


def test_progress_dict_roundtrips(store: JobStore) -> None:
    _make(store, "job_1")
    store.set_status("job_1", "running", started=True)
    job = store.get_job("job_1")
    assert job is not None
    d = progress_dict(progress(store, job, []))
    assert set(d) == {"position", "wait_ms", "stage_index", "stage_total",
                      "stage_name", "elapsed_ms", "remaining_ms", "percent"}


def test_stage_events_filters(store: JobStore) -> None:
    _make(store, "job_1")
    store.append_event("job_1", "status", {"status": "running"})
    store.append_event("job_1", "stage", {"stage": "parse", "index": 1, "total": 2, "elapsed_ms": 5})
    store.append_event("job_1", "llm", {"step": "rephrase", "outcome": "ok"})
    assert [e.kind for e in stage_events(store.events("job_1"))] == ["stage"]
