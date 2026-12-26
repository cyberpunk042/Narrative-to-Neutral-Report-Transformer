"""Submitting a narrative as a job — the one place that does it.

Both the CLI (``fr submit``) and the web surface (``POST /api/jobs``) submit
through here, so the discipline cannot drift between them:

- the narrative goes to a payload file the worker reads; the store keeps a
  fingerprint, never the text (SDD-001 §7),
- enqueue is best-effort: the store is the source of truth, so a job is recorded
  even when Redis is down, and the daemon re-enqueues it (SDD-001 §4).
"""

from __future__ import annotations

import os
import uuid
from pathlib import Path
from typing import Any

from factualexec.config import Config
from factualexec.queue import RedisQueue
from factualexec.store import JobStore


def details_path(reports_dir: Path, job_id: str) -> Path:
    """Where a job's details are kept: who and what the labels of its report stand for."""
    return reports_dir / f"{job_id}.details.json"


def write_private(path: Path, text: str) -> None:
    """Write a file that only this user can read, from its first byte on. Line breaks stay as they are."""
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8", newline="") as file:
        file.write(text)


def submit(
    store: JobStore,
    queue: RedisQueue,
    config: Config,
    text: str,
    options: dict[str, Any],
    *,
    submitted_by: str,
    on_enqueue_error: Any = None,
) -> str:
    """Record one narrative as a job and enqueue it. Returns the job id.

    ``on_enqueue_error`` is called with the exception when Redis is unreachable;
    the CLI prints a note, the web surface ignores it (the job is still queued
    in the store and the daemon will pick it up).
    """
    from factualreport.record import fingerprint

    job_id = f"job_{uuid.uuid4().hex[:12]}"
    request_id = f"req_{uuid.uuid4().hex[:12]}"
    reports_dir = Path(config.store.data_dir).expanduser() / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)
    payload = reports_dir / f"{job_id}.input.txt"
    write_private(payload, text)

    store.create_job(
        job_id=job_id,
        request_id=request_id,
        text_fingerprint=fingerprint(text.encode("utf-8")),
        options=options,
        metadata={"_payload_path": str(payload), "_text_length": len(text)},  # The length: for estimates
        submitted_by=submitted_by,
    )
    try:
        queue.submit(job_id)
    except Exception as e:
        if on_enqueue_error is not None:
            on_enqueue_error(e)
    return job_id
