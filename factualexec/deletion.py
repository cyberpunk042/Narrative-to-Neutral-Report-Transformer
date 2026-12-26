"""Deleting what a job holds: the narrative, the report and the list of names.

What stays is the job's log: when it was submitted, what each step did, and that it was deleted.
It holds no word of the narrative.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from factualexec.store import Job, JobStore
from factualexec.submit import details_path


@dataclass(frozen=True)
class Deleted:
    """What ``delete_old`` did."""

    reports: int  # Files: a report, or its list of names
    narratives: int
    unknown: int  # Narratives that belong to no job. They stay
    failed: int  # Jobs whose files could not be deleted. The next run tries again


def _files(reports_dir: Path, job: Job) -> tuple[set[Path], set[Path]]:
    """Where a job's reports and narratives can be. The store knows the place at the time they were made."""
    reports = {reports_dir / f"{job.job_id}.json", details_path(reports_dir, job.job_id)}
    narratives = {reports_dir / f"{job.job_id}.input.txt"}
    if job.report_path:
        reports.add(Path(job.report_path))
    if job.metadata.get("_payload_path"):
        narratives.add(Path(str(job.metadata["_payload_path"])))
    return reports, narratives


def _remove(paths: set[Path]) -> int:
    there = [path for path in paths if path.exists()]
    for path in there:
        path.unlink(missing_ok=True)
    return len(there)


def delete_job(store: JobStore, reports_dir: Path, job: Job) -> tuple[int, int]:
    """
    Delete what one job holds. Returns how many report files and narratives there were.

    A job that waits or runs is cancelled first: its worker then writes no report, or
    takes back the one it is writing. Doing this twice is no error.
    """
    job = store.cancel(job.job_id)
    reports, narratives = _files(reports_dir, job)
    removed = _remove(reports), _remove(narratives)
    store.forget(job.job_id)
    return removed


def delete_old(store: JobStore, reports_dir: Path, days: int) -> Deleted:
    """Delete what the jobs hold that ended at least this many days ago. The others stay, however old."""
    cutoff = time.time() - days * 86400
    reports = narratives = failed = 0
    for job in store.ended_before(datetime.fromtimestamp(cutoff, UTC)):
        files = set().union(*_files(reports_dir, job))
        if job.error is None and not any(path.exists() for path in files):
            continue  # Deleted before there was a log entry for it. Today would be the wrong date
        try:
            removed = delete_job(store, reports_dir, job)
        except OSError:  # One file that cannot be deleted must not keep all the others
            failed += 1
            continue
        reports += removed[0]
        narratives += removed[1]
    unknown = 0
    if reports_dir.exists():
        for path in reports_dir.glob("*.json"):
            job_id = path.name.removesuffix(".json").removesuffix(".details")
            if store.get_job(job_id) is None and path.stat().st_mtime < cutoff:
                reports += _remove({path})
        unknown = sum(store.get_job(path.name.removesuffix(".input.txt")) is None
                      for path in reports_dir.glob("*.input.txt"))
    return Deleted(reports, narratives, unknown, failed)
