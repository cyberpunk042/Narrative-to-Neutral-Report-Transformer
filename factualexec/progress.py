"""The progress model: queue position, per-stage timing, and the ETA.

SDD-001 §6.1 promised what the user sees::

    #3 in queue · est. wait 40s
    ── running ─────────────────────────────
    NTNRT  stage 4/7  segmentation·parse·classification·clean▸details
           62% · elapsed 8s · est. remaining 5s

This module computes those numbers from the event log and the store — the
same source ``fr watch`` and the web page read — so every consumer shows the
same picture. It is pure computation over data already recorded: no new
plumbing, no Engine touch.

Three numbers, three sources:

- **Queue position** — ``JobStore.queue_position``: how many jobs are ahead
  in line, by ``created_seq``.
- **Est. wait** — position × the mean wall time of recently finished jobs
  (the queue drains at the rate the box actually runs).
- **Est. remaining** — the job's own stage progress against the EWMA of each
  stage's duration on this box (``JobStore.stage_durations_ms``).

Every number is best-effort: with no finished job yet there is nothing to
average, and the estimate is ``None`` rather than a guess. A watcher prints
what it has and says so.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from factualexec.store import Event, Job, JobStore

# How many recent finished jobs the wait estimate averages over. More smooths
# noise; fewer adapts faster. Ten is enough to stead…e.
_WAIT_SAMPLE = 10


@dataclass(frozen=True)
class JobProgress:
    """Everything a watcher needs to draw the progress model, or None per part."""

    position: int | None          # 1 is next; None when not waiting
    wait_ms: int | None           # est. time until this job starts
    stage_index: int | None       # how many NTNRT stages are done
    stage_total: int | None       # how many there are
    stage_name: str | None        # the stage just finished (or in flight)
    elapsed_ms: int | None        # since the job started running
    remaining_ms: int | None      # est. time left in NTNRT from here
    percent: int | None           # stage progress, 0-100


def _mean_ms(values: list[float]) -> float | None:
    return sum(values) / len(values) if values else None


def wall_ms(job: Job) -> float | None:
    """How long a finished job took, start to finish. None if it never ran."""
    if not job.started_at or not job.finished_at:
        return None
    from datetime import datetime

    try:
        start = datetime.fromisoformat(job.started_at)
        end = datetime.fromisoformat(job.finished_at)
    except ValueError:
        return None
    return max(0.0, (end - start).total_seconds() * 1000)


def estimate_wait_ms(store: JobStore) -> float | None:
    """The box's current drain rate: mean wall time of recent finished jobs.

    None when nothing has finished yet — an estimate from no data is a lie.
    """
    recent = [job for job in store.list_jobs(limit=_WAIT_SAMPLE) if job.status == "done"]
    durations = [d for d in (wall_ms(job) for job in recent) if d is not None]
    return _mean_ms(durations)


def stage_events(events: list[Event]) -> list[Event]:
    """The NTNRT ``stage`` events of a job, in order."""
    return [e for e in events if e.kind == "stage"]


def progress(
    store: JobStore,
    job: Job,
    events: list[Event],
    wait_ms_per_job: float | None = None,
) -> JobProgress:
    """The progress model for one job, from its own log and the store's history.

    ``wait_ms_per_job`` is the drain rate (``estimate_wait_ms``); pass None to
    recompute it, or share one estimate across many jobs in a listing.
    """
    position = store.queue_position(job.job_id) if not job.terminal else None
    if wait_ms_per_job is None:
        wait_ms_per_job = estimate_wait_ms(store)
    wait_ms = (
        int(position * wait_ms_per_job)
        if position is not None and wait_ms_per_job is not None
        else None
    )

    stages = stage_events(events)
    if not stages:
        elapsed = _elapsed_ms(job)
        return JobProgress(position, wait_ms, None, None, None, elapsed, None, None)

    last = stages[-1].data
    index = int(last.get("index", 0))
    total = int(last.get("total", 0)) or None
    name = str(last.get("stage", "")) or None
    elapsed = _elapsed_ms(job)
    percent = round(index / total * 100) if total else None

    remaining = _remaining_ms(store, job, index, total)
    return JobProgress(position, wait_ms, index, total, name, elapsed, remaining, percent)


def _elapsed_ms(job: Job) -> int | None:
    """Milliseconds since the job started running, now if still running."""
    from datetime import UTC, datetime

    if not job.started_at:
        return None
    try:
        start = datetime.fromisoformat(job.started_at)
    except ValueError:
        return None
    end = datetime.fromisoformat(job.finished_at) if job.finished_at else datetime.now(UTC)
    return max(0, int((end - start).total_seconds() * 1000))


def _remaining_ms(store: JobStore, job: Job, index: int, total: int | None) -> int | None:
    """Estimated milliseconds left in NTNRT from the job's current stage.

    The stages ahead are priced with the EWMA of each stage's duration on this
    box; the stages behind cost what the job's own elapsed time says they
cost. None when there is no history to average.
    """
    if total is None:
        return None
    if index >= total:
        return 0
    durations = store.stage_durations_ms()
    if not durations:
        return None
    # The estimate is from *now* onward: the stages ahead, each at its EWMA
    # duration on this box. Time already run is not counted again.
    ahead = sum(durations.get(_stage_at(store, job, i), 0.0) for i in range(index + 1, total))
    return int(ahead)


def _stage_at(store: JobStore, job: Job, index: int) -> str:
    """The name of stage ``index`` from the job's own log, "" if unknown."""
    stages = stage_events(store.events(job.job_id))
    if 0 <= index < len(stages):
        return str(stages[index].data.get("stage", ""))
    return ""


def format_progress(p: JobProgress) -> str:
    """The progress model as one line, for ``fr status``/``fr watch``.

    Prints what is known and omits what is not — never a zero or a guess where
    there is no data.
    """
    parts: list[str] = []
    if p.position is not None:
        wait = f" · est. wait {p.wait_ms / 1000:.0f}s" if p.wait_ms is not None else ""
        parts.append(f"#{p.position} in queue{wait}")
    if p.stage_index is not None and p.stage_total:
        pct = f" · {p.percent}%" if p.percent is not None else ""
        elapsed = f" · elapsed {p.elapsed_ms / 1000:.0f}s" if p.elapsed_ms is not None else ""
        remaining = f" · est. remaining {p.remaining_ms / 1000:.0f}s" if p.remaining_ms is not None else ""
        parts.append(
            f"NTNRT stage {p.stage_index}/{p.stage_total}"
            + (f" {p.stage_name}" if p.stage_name else "")
            + pct + elapsed + remaining
        )
    elif p.stage_index is not None:
        parts.append(f"NTNRT stage {p.stage_index} (total unknown)")
    return " · ".join(parts) if parts else "no progress yet"


def progress_dict(p: JobProgress) -> dict[str, Any]:
    """The progress model as JSON, for the web API."""
    return {
        "position": p.position,
        "wait_ms": p.wait_ms,
        "stage_index": p.stage_index,
        "stage_total": p.stage_total,
        "stage_name": p.stage_name,
        "elapsed_ms": p.elapsed_ms,
        "remaining_ms": p.remaining_ms,
        "percent": p.percent,
    }
