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
    estimate,
    format_progress,
    learn_pace,
    progress,
    progress_dict,
    stage_events,
    wall_ms,
)
from factualexec.store import JobStore

NOW = datetime(2026, 12, 26, 12, 0, tzinfo=UTC)


@pytest.fixture(autouse=True)
def stopped_clock(monkeypatch: pytest.MonkeyPatch) -> None:
    """However long a test takes to write its jobs, no time passes for them."""
    monkeypatch.setattr("factualexec.progress._now", lambda: NOW)


@pytest.fixture()
def store(tmp_path) -> JobStore:
    s = JobStore(tmp_path)
    yield s
    s.close()


def _make(store: JobStore, job_id: str, length: int | None = 1000) -> None:
    store.create_job(
        job_id=job_id,
        request_id=f"req_{job_id}",
        text_fingerprint="sha256:abc",
        options={"mode": "report"},
        metadata={} if length is None else {"_text_length": length},
    )


def _learn(store: JobStore, job_id: str, length: int, *steps_ms: int) -> None:
    """A finished job whose stages took this long, the last number being the time after them."""
    _make(store, job_id, length)
    *stages, _ = steps_ms
    store.set_status(job_id, "running", started=True)
    for i in range(len(stages)):
        store.append_event(job_id, "stage", {"stage": f"s{i}", "index": i + 1, "total": len(stages),
                                             "elapsed_ms": sum(stages[:i + 1])})
    store.set_status(job_id, "done")
    start = datetime.now(UTC) - timedelta(hours=1)
    with store._write() as conn:  # noqa: SLF001
        conn.execute("UPDATE jobs SET started_at = ?, finished_at = ? WHERE job_id = ?",
                     (start.isoformat(), (start + timedelta(milliseconds=sum(steps_ms))).isoformat(), job_id))


def _run(store: JobStore, job_id: str, length: int | None, done: int = 0, total: int = 2, ago_ms: int = 0,
         took_ms: int | None = None) -> None:
    """A running job that finished its last stage (or began) so long ago."""
    _make(store, job_id, length)
    store.set_status(job_id, "running", started=True)
    if done:
        store.append_event(job_id, "stage", {"stage": "s", "index": done, "total": total,
                                             "elapsed_ms": length // 10 if took_ms is None and length else took_ms or 1})
    moment = (NOW - timedelta(milliseconds=ago_ms)).isoformat()
    with store._write() as conn:  # noqa: SLF001
        conn.execute("UPDATE jobs SET started_at = ? WHERE job_id = ?", (moment, job_id))
        conn.execute("UPDATE events SET at = ? WHERE job_id = ?", (moment, job_id))


def _of(store: JobStore, job_id: str, workers: int = 1) -> JobProgress:
    job = store.get_job(job_id)
    assert job is not None
    return progress(store, job, store.events(job_id), workers)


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


def test_queue_position_counts_only_waiting(store: JobStore) -> None:
    _make(store, "job_1")
    _make(store, "job_2")
    _make(store, "job_3")
    assert store.queue_position("job_1") == 1
    assert store.queue_position("job_3") == 3
    store.set_status("job_1", "running", started=True)
    assert store.queue_position("job_1") is None  # left the line
    assert store.queue_position("job_2") == 1  # and job_3 moved up


def test_progress_of_a_running_job(store: JobStore) -> None:
    _make(store, "job_1")
    _make(store, "job_2")
    store.set_status("job_1", "running", started=True)
    store.append_event("job_1", "stage", {
        "phase": "ntnrt", "stage": "parse", "index": 1, "total": 4, "elapsed_ms": 120,
    })
    job = store.get_job("job_1")
    assert job is not None
    p = progress(store, job, store.events("job_1"), 1)
    assert p.position is None  # running: it left the line
    assert p.stage_index == 1
    assert p.stage_total == 4
    assert p.percent == 25
    assert p.stage_name == "parse"
    # The job still waiting shows its position.
    other = store.get_job("job_2")
    assert other is not None
    assert progress(store, other, store.events("job_2"), 1).position == 1


def test_a_longer_text_takes_longer(store: JobStore) -> None:
    _learn(store, "old", 1000, 100, 200, 50)
    _run(store, "short", 1000)
    _run(store, "long", 50_000)
    assert _of(store, "short").remaining_ms == pytest.approx(300, abs=1)
    assert _of(store, "long").remaining_ms == pytest.approx(15_000, abs=1)


def test_remaining_counts_down_within_a_stage_and_never_below_zero(store: JobStore) -> None:
    _learn(store, "old", 1000, 100, 200, 50)
    _run(store, "job_1", 100_000, done=1, ago_ms=5_000)  # The second stage takes 20 seconds
    assert _of(store, "job_1").remaining_ms == pytest.approx(15_000, abs=1)
    _run(store, "job_2", 1000, done=1, ago_ms=5_000)
    assert _of(store, "job_2").remaining_ms == 0
    _run(store, "job_3", 1000, done=2)
    assert _of(store, "job_3").remaining_ms == 0


def test_a_job_that_goes_slower_than_the_pace_is_given_more_time(store: JobStore) -> None:
    _learn(store, "old", 1000, 500, 500, 0)
    _run(store, "as_usual", 10_000, done=1, took_ms=5_000)
    _run(store, "slowed", 10_000, done=1, took_ms=10_000)
    assert _of(store, "as_usual").remaining_ms == pytest.approx(5_000, abs=1)
    assert 8_000 < (_of(store, "slowed").remaining_ms or 0) < 10_000
    _make(store, "next", 1000)
    assert _of(store, "next", workers=2).wait_ms == pytest.approx(5_000, abs=1)


def test_a_stage_that_is_overdue_raises_the_estimate(store: JobStore) -> None:
    _learn(store, "old", 1000, 100, 100, 100, 0)
    _run(store, "job_1", 10_000, total=3, ago_ms=1_000)  # On time: the first stage takes one second
    _run(store, "job_2", 10_000, total=3, ago_ms=3_000)
    assert _of(store, "job_1").remaining_ms == pytest.approx(2_000, abs=1)
    assert (_of(store, "job_2").remaining_ms or 0) > 4_000


def test_no_estimate_without_something_to_learn_from(store: JobStore) -> None:
    _run(store, "job_1", 1000, done=1)
    _make(store, "job_2")
    assert _of(store, "job_1").remaining_ms is None
    assert _of(store, "job_2").wait_ms is None


def test_no_estimate_for_jobs_from_before(store: JobStore) -> None:
    _learn(store, "old", 1000, 100, 200, 50)
    _run(store, "job_1", None, done=1)
    assert _of(store, "job_1").remaining_ms is None  # Its length is not known
    _run(store, "job_2", 1000, done=1, total=9)
    assert _of(store, "job_2").remaining_ms is None  # An Engine with other stages


def test_the_first_job_of_a_worker_does_not_spoil_the_pace(store: JobStore) -> None:
    _learn(store, "loads_the_model", 500, 1200, 100, 25)
    for i in range(3):
        _learn(store, f"job_{i}", 1000, 100, 200, 50)
    pace = learn_pace(store)
    assert pace is not None
    assert pace.stages == pytest.approx((0.1, 0.2)) and pace.after == pytest.approx(0.05)


def test_stages_of_an_older_engine_do_not_count(store: JobStore) -> None:
    _learn(store, "old", 1000, 900, 900, 900, 900)
    _learn(store, "new", 1000, 100, 200, 50)
    pace = learn_pace(store)
    assert pace is not None and pace.stages == pytest.approx((0.1, 0.2))


def test_the_wait_counts_what_runs_and_what_stands_ahead(store: JobStore) -> None:
    _learn(store, "old", 1000, 100, 200, 50)  # 0.35 ms for each character, in all
    _run(store, "runs", 100_000, ago_ms=5_000)
    _make(store, "first", 20_000)
    _make(store, "second", 1000)
    assert _of(store, "first").position == 1
    assert _of(store, "first").wait_ms == pytest.approx(30_000, abs=1)
    assert _of(store, "second").wait_ms == pytest.approx(37_000, abs=1)
    # With a second worker the first starts at once, and the second after it
    assert _of(store, "first", workers=2).wait_ms == 0
    assert _of(store, "second", workers=2).wait_ms == pytest.approx(7_000, abs=1)


def test_the_wait_is_not_told_behind_a_job_of_unknown_length(store: JobStore) -> None:
    _learn(store, "old", 1000, 100, 200, 50)
    _make(store, "first", None)
    _make(store, "second", 1000)
    assert _of(store, "first").wait_ms == 0
    assert _of(store, "second").wait_ms is None


def test_a_listing_shares_one_estimate(store: JobStore) -> None:
    _learn(store, "old", 1000, 100, 200, 50)
    _make(store, "first", 20_000)
    _make(store, "second", 1000)
    second = store.get_job("second")
    assert second is not None
    assert progress(store, second, [], 1, estimate(store, 1)) == _of(store, "second")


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
    d = progress_dict(progress(store, job, [], 1))
    assert set(d) == {"position", "wait_ms", "stage_index", "stage_total",
                      "stage_name", "elapsed_ms", "remaining_ms", "percent"}


def test_stage_events_filters(store: JobStore) -> None:
    _make(store, "job_1")
    store.append_event("job_1", "status", {"status": "running"})
    store.append_event("job_1", "stage", {"stage": "parse", "index": 1, "total": 2, "elapsed_ms": 5})
    store.append_event("job_1", "llm", {"step": "rephrase", "outcome": "ok"})
    assert [e.kind for e in stage_events(store.events("job_1"))] == ["stage"]
