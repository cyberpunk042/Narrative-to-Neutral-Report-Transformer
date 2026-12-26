"""The worker: pulls jobs from the queue, runs the Engine, records everything.

SDD-001 §5–§7. One worker makes one report at a time, with an Engine and a
language model of its own, so concurrency is ``[queue].workers``. Whether a
worker is a process or a thread is the daemon's choice (``daemon.pool_of``).

The worker is the only place that touches all three: the queue (pull/ack), the
store (status + event log), and the Engine (run). It reports progress through
the Engine's pass hook and the AI steps, so a watcher sees the job move through
NTNRT stages and then, if enabled, the LLM phase — with the guard's verdict
visible, never silent.
"""

from __future__ import annotations

import threading
import time
import traceback
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from factualexec.config import Config
from factualexec.queue import QueuedJob, QueueError, RedisQueue
from factualexec.store import JobStore, StoreError
from factualexec.submit import details_path, write_private

# The Engine and its options are imported lazily inside run_job so that
# importing this module (and testing the worker's bookkeeping) does not pay
# for loading the language model.


@dataclass
class WorkerState:
    """What one worker has done, for logs and ``fr status``."""

    worker_id: str
    jobs_run: int = 0
    jobs_failed: int = 0
    last_job: str | None = None


def make_progress_writer(store: JobStore, job_id: str) -> Any:
    """
    A pass hook that appends a ``stage`` event per completed NTNRT pass.

    The Engine calls ``hook(pass_name, index, total)`` after each pass. The
    event carries the stage count so a watcher can draw ``stage i/n`` and an
    ETA without asking the worker anything.
    """
    started = time.monotonic()

    def hook(pass_name: str, index: int, total: int) -> None:
        store.append_event(job_id, "stage", {
            "phase": "ntnrt",
            "stage": pass_name,
            "index": index,
            "total": total,
            "elapsed_ms": int((time.monotonic() - started) * 1000),
        })

    return hook


def run_job(
    store: JobStore,
    queue: RedisQueue,
    job: QueuedJob,
    worker_id: str,
    config: Config,
    reports_dir: Path,
) -> str:
    """
    Run one job to a terminal status. Returns the final status.

    The job is claimed already (the caller pulled it). This function:
    marks it running, runs the Engine with a progress hook, writes the report,
    records the outcome, and acknowledges the queue entry. It never raises: a
    job that explodes is ``failed``, with the trace in the event log — the
    queue must keep moving. A job cancelled while it runs stays ``cancelled``:
    its report is thrown away.
    """
    job_record = store.get_job(job.job_id)
    if job_record is None:
        # The store lost the job (should not happen — it is the source of
        # truth). Nothing to run; ack so the entry does not loop forever.
        queue.acknowledge(job.stream_id)
        return "failed"

    if job_record.terminal:
        # Cancelled or already finished while it waited. Ack and skip.
        queue.acknowledge(job.stream_id)
        return job_record.status

    started = time.monotonic()
    status = "failed"
    try:
        if _starts(store, job.job_id) >= MAX_STARTS:
            store.set_status(job.job_id, "failed",
                             error=f"The worker was stopped {MAX_STARTS} times while it made this report")
            return status
        store.set_status(job.job_id, "running", started=True)
        # Lazy: loading the Engine and the language model happens here, once
        # per worker process, not at import.

        engine = _engine_for(worker_id)
        # Wire the progress hook so a watcher sees each NTNRT pass (SDD-001 §6).
        hook = make_progress_writer(store, job.job_id)
        setter = getattr(engine, "set_progress_hook", None)
        if setter is not None:
            setter(hook)
        options = _options_for(job_record.options, config)
        report = engine.run(
            text=_text_of(store, job.job_id),
            options=options,
            # "_payload_path" and the like are the platform's own, not for the report
            metadata={k: v for k, v in job_record.metadata.items() if not k.startswith("_")},
            request_id=job_record.request_id,
        )
        now = store.get_job(job.job_id)
        if now is not None and now.terminal:
            return now.status  # cancelled meanwhile: no report is written
        # Progress for the LLM phase: the Engine's run() completes NTNRT, then
        # the AI steps run inside it. Record what models were used.
        writing = getattr(report.record, "writing_models", None) or []
        for model in writing:
            store.append_event(job.job_id, "llm", {
                "step": getattr(model, "step", ""),
                "provider": getattr(model, "provider", ""),
                "model": getattr(model, "model", ""),
                "outcome": getattr(model, "outcome", ""),
            })

        report_path = _write_report(reports_dir, job.job_id, report)
        # "refused" is about the text, "error" is about us: the submitter must not be told the wrong one
        status = {"success": "done", "partial": "done", "refused": "refused"}.get(
            report.result.status.value, "failed"
        )
        error = None
        if status == "failed":  # Codes only: a message can contain words of the narrative
            codes = [d.code for d in report.result.diagnostics if d.level.value == "error"]
            error = f"The Engine made no report: {', '.join(codes) or 'no reason given'}"
        store.set_status(job.job_id, status, report_path=str(report_path), error=error)
        store.append_event(job.job_id, "completed", {
            "status": status,
            "total_ms": int((time.monotonic() - started) * 1000),
            "code_fingerprint": report.record.code,
            "report_path": str(report_path),
        })
    except Exception as e:
        status = "failed"
        try:
            store.set_status(job.job_id, "failed", error=f"{type(e).__name__}: {e}",
                             trace=traceback.format_exc(limit=8))
        except StoreError:
            # Cancelled or deleted while it ran. That is final, and no reason to stop the worker
            (reports_dir / f"{job.job_id}.json").unlink(missing_ok=True)
            details_path(reports_dir, job.job_id).unlink(missing_ok=True)
            return "cancelled"
    finally:
        queue.acknowledge(job.stream_id)
    return status


# A text that kills its worker comes back to the queue. Without an end it would kill one after the other
MAX_STARTS = 3


def _starts(store: JobStore, job_id: str) -> int:
    """How often a worker has begun this job."""
    return sum(e.kind == "status" and e.data.get("status") == "running" for e in store.events(job_id))


# -- per-worker Engine, loaded once -------------------------------------------------

_ENGINES: dict[str, Any] = {}


def _engine_for(worker_id: str) -> Any:
    """One Engine per worker, built on first use."""
    if worker_id not in _ENGINES:
        from factualreport import Engine

        _ENGINES[worker_id] = Engine()
    return _ENGINES[worker_id]


def prepare(worker_id: str) -> None:
    """Load the language model now, so that the first report does not wait for it."""
    _engine_for(worker_id)


def _options_for(snapshot: dict[str, Any], config: Config | None = None) -> Any:
    """Rebuild Options from the submitted snapshot. Unknown keys are errors.

    The daemon's ``[llm]`` config is the default when the request does not say:
    ``provider = "ollama"`` turns on the local reviewer (the Logic tier by
    default, SDD-001 decision 4), and ``model`` names it. A request that sets
    ``ai_review`` itself wins; the config never overrides an explicit request.
    """
    from factualreport import Options

    known = set(Options.__dataclass_fields__)
    kwargs = {k: v for k, v in snapshot.items() if k in known}
    if config is not None and config.llm.provider != "off" and "ai_review" not in kwargs:
        kwargs["ai_review"] = config.llm.provider
        if config.llm.model and "ai_review_model" not in kwargs:
            kwargs["ai_review_model"] = config.llm.model
    return Options(**kwargs)


def _text_of(store: JobStore, job_id: str) -> str:
    """
    The narrative to run.

    B1 stores a fingerprint, not the text — the platform must not keep user
    narratives longer than the job needs them. The worker reads the text from
    the job's payload file if the submitter provided one, else it was a
    dry-run and there is nothing to transform. (B2 keeps this simple; a real
    submit path lands with the CLI in B3.)
    """
    job = store.get_job(job_id)
    payload = job.metadata.get("_payload_path") if job else None
    if payload:
        return Path(str(payload)).read_text(encoding="utf-8")
    return ""


def _write_report(reports_dir: Path, job_id: str, report: Any) -> Path:
    """Write the report as JSON next to the job, for ``fr history`` to find."""
    reports_dir.mkdir(parents=True, exist_ok=True)
    path = reports_dir / f"{job_id}.json"
    write_private(path, report.to_json())
    details = getattr(report, "details", None)
    if details is not None:  # In a file of their own: the report must never hold them
        write_private(details_path(reports_dir, job_id), details.to_json())
    return path


# Well below the 30 seconds after which ``RedisQueue.claim`` takes a worker for dead
KEEP_EVERY_SECONDS = 5.0


@contextmanager
def _claim_kept(queue: RedisQueue, worker_id: str, job: QueuedJob) -> Iterator[None]:
    """Renew the claim while the job runs. Else a second worker would run a long job too."""
    ended = threading.Event()

    def renew() -> None:
        while not ended.wait(KEEP_EVERY_SECONDS):
            try:
                queue.keep(worker_id, job.stream_id)
            except QueueError:
                pass  # Redis is away for a moment. The job goes on, and the next try may succeed

    thread = threading.Thread(target=renew, name=f"{worker_id}-claim", daemon=True)
    thread.start()
    try:
        yield
    finally:
        ended.set()
        thread.join()


def worker_loop(
    store: JobStore,
    queue: RedisQueue,
    config: Config,
    worker_id: str,
    reports_dir: Path,
    running: Any = None,
) -> WorkerState:
    """
    Pull and run jobs until stopped. One job at a time, then back to the queue.

    ``running`` is a callable returning True while the worker should keep going
    (checked between jobs, not during one — a running report always finishes).
    The daemon passes ``Daemon.running``; ``None`` means run forever.
    """
    state = WorkerState(worker_id=worker_id)
    while running is None or running():
        claimed = queue.claim(worker_id, block_ms=config.queue.poll_ms, count=1)
        if not claimed:
            continue
        job = claimed[0]
        state.last_job = job.job_id
        with _claim_kept(queue, worker_id, job):
            status = run_job(store, queue, job, worker_id, config, reports_dir)
        if status == "failed":
            state.jobs_failed += 1
        else:
            state.jobs_run += 1
        # Telemetry is best-effort and never blocks a job: a dead collector is
        # skipped, not retried here (the daemon's export loop owns retries).
        if config.telemetry.endpoint:
            _export_quietly(store, config)
    return state


def _export_quietly(store: JobStore, config: Config) -> None:
    """One telemetry pass, swallowing every error: telemetry must not disturb."""
    try:
        from factualexec.telemetry import export_once

        export_once(store, config)
    except Exception:
        pass
