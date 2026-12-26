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

**What a job costs grows with its text,** almost evenly: about 0.3 ms per
character from 300 to 20,000 characters (measured 2026-12-26). So the box's
pace is learned per character, from the last jobs that were done, for each
stage and for what comes after the stages:

- **Queue position** — ``JobStore.queue_position``: how many jobs are ahead
  in line, by ``created_seq``.
- **Est. wait** — what the running jobs still need and what the jobs ahead
  need, shared among the workers.
- **Est. remaining** — the stages ahead, plus the rest of the one in flight,
  corrected by how fast the job has been so far.

Every number is best-effort: with no finished job yet there is nothing to
learn from, and the estimate is ``None`` rather than a guess. A watcher prints
what it has and says so.
"""

from __future__ import annotations

import heapq
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from factualexec.store import Event, Job, JobStore

# How many recent finished jobs the pace is learned from. More smooths noise;
# fewer adapts faster to a changed machine.
_SAMPLE = 10

# How much the learned pace weighs against what a job shows itself, as a share of
# the whole job. Without it the first, tiny stages would decide.
_TRUST = 0.15


@dataclass(frozen=True)
class JobProgress:
    """Everything a watcher needs to draw the progress model, or None per part."""

    position: int | None          # 1 is next; None when not waiting
    wait_ms: int | None           # est. time until this job starts
    stage_index: int | None       # how many NTNRT stages are done
    stage_total: int | None       # how many there are
    stage_name: str | None        # the stage just finished (or in flight)
    elapsed_ms: int | None        # since the job started running
    remaining_ms: int | None      # est. time left in NTNRT from now
    percent: int | None           # stage progress, 0-100


def wall_ms(job: Job) -> float | None:
    """How long a finished job took, start to finish. None if it never ran."""
    if not job.started_at or not job.finished_at:
        return None
    try:
        start = datetime.fromisoformat(job.started_at)
        end = datetime.fromisoformat(job.finished_at)
    except ValueError:
        return None
    return max(0.0, (end - start).total_seconds() * 1000)


def _now() -> datetime:
    """A function of its own, so that a test can stop the clock."""
    return datetime.now(UTC)


def text_length(job: Job) -> int | None:
    """How many characters the job's text has. None for a job from before 0.11.1."""
    length = job.metadata.get("_text_length")
    return length if isinstance(length, int) and length > 0 else None


@dataclass(frozen=True)
class Pace:
    """What this box needs per character: for each stage, and for the rest after the last one."""

    stages: tuple[float, ...]
    after: float


def _typical(rates: list[tuple[float, int]]) -> float:
    """The median rate, where a longer text counts for more.

    A median, because the first job of each worker also loads the language
    model. By length, because a short text says little about a long one.
    """
    half = sum(length for _, length in rates) / 2
    passed = 0
    for rate, length in sorted(rates):
        passed += length
        if passed >= half:
            break
    return rate


def learn_pace(store: JobStore) -> Pace | None:
    """The pace of the last jobs that were done. None when there is none to learn from."""
    seen: list[tuple[int, list[float]]] = []  # Text length, and the ms of each stage and of the rest
    for job in store.list_jobs(limit=_SAMPLE, status="done"):
        length, wall = text_length(job), wall_ms(job)
        if length is None or wall is None:
            continue
        ends = [float(e.data.get("elapsed_ms", 0)) for e in stage_events(store.events(job.job_id))]
        if not ends:
            continue
        steps = [max(0.0, end - start) for start, end in zip([0.0, *ends], [*ends, wall], strict=False)]
        if not seen or len(steps) == len(seen[0][1]):  # An older Engine with other stages does not count
            seen.append((length, steps))
    if not seen:
        return None
    *stages, after = (
        _typical([(steps[i] / length, length) for length, steps in seen]) for i in range(len(seen[0][1]))
    )
    return Pace(tuple(stages), after)


@dataclass(frozen=True)
class _Left:
    """What a running job still needs."""

    rules: float      # ms until the last stage is done
    whole: float      # ms until the job is done
    slowness: float   # how its time compares with the pace: 2 is twice as slow


def _left_ms(pace: Pace, job: Job, events: list[Event]) -> _Left | None:
    """What a running job still needs. None if it cannot be told.

    Two jobs at once can slow each other down: a little if each worker is a
    process, much if they are threads of an ordinary Python. A job's own log
    shows how fast it really goes.
    """
    length = text_length(job)
    stages = stage_events(events)
    done = int(stages[-1].data.get("index", 0)) if stages else 0
    if length is None or done > len(pace.stages) or (
            stages and int(stages[-1].data.get("total", 0)) != len(pace.stages)):
        return None
    steps = [rate * length for rate in (*pace.stages, pace.after)]
    took = float(stages[-1].data.get("elapsed_ms", 0)) if stages else 0.0
    trust = _TRUST * sum(steps)
    since = _since_ms(stages[-1].at if stages else job.started_at)
    slowness = 1.0
    if trust:
        slowness = max(
            (took + trust) / (sum(steps[:done]) + trust),
            (took + since + trust) / (sum(steps[:done + 1]) + trust),  # The one in flight may be overdue
        )
    ahead = [step * slowness for step in steps[done:]]
    ahead[0] = max(0.0, ahead[0] - since)
    return _Left(sum(ahead[:len(pace.stages) - done]), sum(ahead), slowness)


def _since_ms(moment: str | None) -> float:
    try:
        return max(0.0, (_now() - datetime.fromisoformat(moment or "")).total_seconds() * 1000)
    except ValueError:
        return 0.0


def estimate_waits_ms(store: JobStore, workers: int, pace: Pace | None) -> dict[str, float]:
    """How long each waiting job waits until it starts. A job that cannot be told is left out.

    Each job goes to the worker that is free first, as the daemon does it.
    """
    if pace is None:
        return {}
    free: list[float] = []
    slowness: list[float] = []
    # A job that a crash left as "running" must not take a worker away: the newest ones count
    for job in store.list_jobs(limit=workers, status="running"):
        left = _left_ms(pace, job, store.events(job.job_id))
        if left is None:
            return {}
        free.append(left.whole)
        slowness.append(left.slowness)
    free += [0.0] * (workers - len(free))
    heapq.heapify(free)
    each = (sum(pace.stages) + pace.after) * (sum(slowness) / len(slowness) if slowness else 1.0)
    waits: dict[str, float] = {}
    for job in store.waiting_jobs():
        waits[job.job_id] = free[0]
        length = text_length(job)
        if length is None:
            break  # Whoever stands behind it cannot be told either
        heapq.heapreplace(free, free[0] + each * length)
    return waits


def stage_events(events: list[Event]) -> list[Event]:
    """The NTNRT ``stage`` events of a job, in order."""
    return [e for e in events if e.kind == "stage"]


def progress(
    store: JobStore,
    job: Job,
    events: list[Event],
    workers: int,
    estimates: tuple[Pace | None, dict[str, float]] | None = None,
) -> JobProgress:
    """The progress model for one job, from its own log and the store's history.

    ``workers`` is how many jobs the daemon runs at once. ``estimates`` is what
    ``estimate`` returns; pass it to share it across the jobs of a listing.
    """
    waiting = job.status in ("queued", "accepted")
    pace, waits = (None, {}) if job.terminal else estimates or estimate(store, workers)
    position = store.queue_position(job.job_id) if waiting else None
    wait = waits.get(job.job_id) if waiting else None
    left = _left_ms(pace, job, events) if pace and job.status == "running" else None

    stages = stage_events(events)
    last = stages[-1].data if stages else {}
    index = int(last.get("index", 0)) if stages else None
    total = int(last.get("total", 0)) or None
    remaining = 0 if total and index and index >= total else None if left is None else int(left.rules)
    return JobProgress(
        position=position,
        wait_ms=None if wait is None else int(wait),
        stage_index=index,
        stage_total=total,
        stage_name=str(last.get("stage", "")) or None,
        elapsed_ms=_elapsed_ms(job),
        remaining_ms=remaining,
        percent=round(index / total * 100) if total and index is not None else None,
    )


def estimate(store: JobStore, workers: int) -> tuple[Pace | None, dict[str, float]]:
    """The pace of this box, and how long each waiting job waits."""
    pace = learn_pace(store)
    return pace, estimate_waits_ms(store, workers, pace)


def _elapsed_ms(job: Job) -> int | None:
    """Milliseconds since the job started running, now if still running."""
    if not job.started_at:
        return None
    try:
        start = datetime.fromisoformat(job.started_at)
    except ValueError:
        return None
    end = datetime.fromisoformat(job.finished_at) if job.finished_at else _now()
    return max(0, int((end - start).total_seconds() * 1000))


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
