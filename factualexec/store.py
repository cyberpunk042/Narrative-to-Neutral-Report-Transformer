"""The job store: jobs and their event log, in SQLite.

The store is the source of truth (SDD-001 §4, §7). Redis holds the queue so
workers can pull fast; losing Redis never loses a job or an event. Everything
a consumer ever asks — status, history, progress, the audit trail — is answered
from here.

Conventions this module keeps:

- **Append-only events.** ``append_event`` never updates or deletes. The audit
  trail is what it is because nothing can edit it after the fact. One exception:
  an error text can hold words of the narrative, so ``forget`` cuts it down to
  the kind of error when a job's report is deleted.
- **One connection per writer.** SQLite allows one writer at a time; the store
  opens its own connection per call through a small lock rather than sharing a
  connection across threads (the daemon may run several).
- **No schema surprises.** ``PRAGMA user_version`` gates migrations; a database
  from a newer platform is refused, never half-read.
"""

from __future__ import annotations

import json
import sqlite3
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

_SCHEMA_VERSION = 1

# The lifecycle (SDD-001 §5.1). ``refused`` is a first-class outcome: the
# Engine's contract for empty/too-long/non-English text, surfaced not errored.
JobStatus = str  # queued | accepted | running | done | refused | failed | cancelled

_TERMINAL = {"done", "refused", "failed", "cancelled"}


class StoreError(RuntimeError):
    """The store cannot be read or written as asked."""


@dataclass(frozen=True)
class Job:
    """One job, as the store holds it."""

    job_id: str
    status: str
    request_id: str
    text_fingerprint: str
    options: dict[str, Any]
    metadata: dict[str, Any]
    submitted_by: str
    created_at: str
    created_seq: int
    updated_at: str
    started_at: str | None
    finished_at: str | None
    report_path: str | None
    error: str | None
    code_fingerprint: str

    @property
    def terminal(self) -> bool:
        return self.status in _TERMINAL


@dataclass(frozen=True)
class Event:
    """One line of a job's event log (SDD-001 §7)."""

    job_id: str
    seq: int
    at: str
    kind: str
    data: dict[str, Any]


def error_kind(error: str) -> str:
    """What went wrong, without the message: that can hold words of the narrative."""
    return error.partition(":")[0]


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="milliseconds")


class JobStore:
    """Jobs and events, in one SQLite file.

    Args:
        data_dir: Where the file lives (``StoreConfig.data_dir``). Created if
            missing. Pass ``":memory:"`` as ``path`` for tests.
    """

    def __init__(self, data_dir: str | Path, path: str | Path | None = None) -> None:
        if path is not None:
            self.path = Path(path)
            if str(self.path) != ":memory:":
                self.path.parent.mkdir(parents=True, exist_ok=True)
        else:
            root = Path(data_dir).expanduser()
            root.mkdir(parents=True, exist_ok=True)
            self.path = root / "jobs.sqlite"
        self._lock = threading.Lock()
        self._shared: sqlite3.Connection | None = None
        if str(self.path) == ":memory:":
            # One shared connection carries an in-memory database; every other
            # store opens and closes its own.
            self._shared = self._connect()
        self._init_schema()

    # -- connections ------------------------------------------------------------

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.path, timeout=30.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA journal_mode = WAL")
        # Overwrite what is replaced or moved, on every write: ``forget`` could not find old copies
        conn.execute("PRAGMA secure_delete = ON")
        return conn

    @contextmanager
    def _write(self) -> Iterator[sqlite3.Connection]:
        with self._lock:
            conn = self._shared or self._connect()
            try:
                yield conn
                conn.commit()
            except Exception:
                conn.rollback()
                raise

    @contextmanager
    def _read(self) -> Iterator[sqlite3.Connection]:
        conn = self._shared or self._connect()
        try:
            yield conn
        finally:
            if self._shared is None:
                conn.close()

    def _next_seq(self) -> int:
        """One more than the highest created_seq so far: jobs order even inside
        one millisecond, which is how a fast submit loop behaves."""
        with self._read() as conn:
            row = conn.execute("SELECT COALESCE(MAX(created_seq), 0) FROM jobs").fetchone()
        return int(row[0]) + 1

    def _init_schema(self) -> None:
        if self._shared is not None:
            # In-memory store: the one shared connection carries the schema.
            self._shared.executescript(_SCHEMA)
            return
        with self._write() as conn:
            version = conn.execute("PRAGMA user_version").fetchone()[0]
            if version > _SCHEMA_VERSION:
                raise StoreError(
                    f"{self.path} was written by a newer platform "
                    f"(schema {version}, this one reads {_SCHEMA_VERSION})"
                )
            conn.executescript(_SCHEMA)
            conn.execute(f"PRAGMA user_version = {_SCHEMA_VERSION}")

    # -- jobs ---------------------------------------------------------------------

    def create_job(
        self,
        job_id: str,
        request_id: str,
        text_fingerprint: str,
        options: dict[str, Any],
        metadata: dict[str, Any] | None = None,
        submitted_by: str = "",
        code_fingerprint: str = "",
    ) -> Job:
        """Record a submitted job, before it is queued. Ids are unique."""
        now = _now()
        try:
            with self._write() as conn:
                conn.execute(
                    """INSERT INTO jobs
                       (job_id, status, request_id, text_fingerprint, options, metadata,
                        submitted_by, created_seq, created_at, updated_at, code_fingerprint)
                       VALUES (?, 'queued', ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (
                        job_id, request_id, text_fingerprint,
                        json.dumps(options, sort_keys=True),
                        json.dumps(metadata or {}, sort_keys=True),
                        submitted_by, self._next_seq(), now, now, code_fingerprint,
                    ),
                )
        except sqlite3.IntegrityError as e:
            raise StoreError(f"job id {job_id} already exists") from e
        self.append_event(job_id, "submitted", {
            "request_id": request_id,
            "text_fingerprint": text_fingerprint,
            "options": options,
            "metadata": metadata or {},
            "submitted_by": submitted_by,
            "code_fingerprint": code_fingerprint,
        })
        return self.get_job(job_id)  # type: ignore[return-value]

    def get_job(self, job_id: str) -> Job | None:
        with self._read() as conn:
            row = conn.execute("SELECT * FROM jobs WHERE job_id = ?", (job_id,)).fetchone()
        return _job_from_row(row) if row else None

    def set_status(
        self,
        job_id: str,
        status: str,
        *,
        started: bool = False,
        report_path: str | None = None,
        error: str | None = None,
        trace: str | None = None,
    ) -> Job:
        """Move a job to a new status. Terminal statuses are final.

        The status and its log entries are written together. So nobody can end or
        delete the job in between, and no entry comes after that.
        """
        current = self.get_job(job_id)
        if current is None:
            raise StoreError(f"no job {job_id}")
        if current.terminal and status != current.status:
            raise StoreError(f"job {job_id} is {current.status}; it cannot become {status}")
        if status not in _ALL_STATUSES:
            raise StoreError(f"unknown status {status!r}")
        now = _now()
        fields = ["status = ?", "updated_at = ?"]
        values: list[Any] = [status, now]
        if started:
            fields.append("started_at = ?")
            values.append(now)
        if status in _TERMINAL:
            fields.append("finished_at = ?")
            values.append(now)
        if report_path is not None:
            fields.append("report_path = ?")
            values.append(report_path)
        if error is not None:
            fields.append("error = ?")
            values.append(error)
        values.append(job_id)
        ended = ", ".join("?" * len(_TERMINAL))
        with self._write() as conn:
            changed = conn.execute(
                f"UPDATE jobs SET {', '.join(fields)} WHERE job_id = ? "
                f"AND (status = ? OR status NOT IN ({ended}))",
                [*values, status, *_TERMINAL],
            ).rowcount
            if not changed:
                raise StoreError(f"job {job_id} has ended meanwhile; it cannot become {status}")
            self._insert_event(conn, job_id, "status", {"status": status, **({"error": error} if error else {})})
            if trace is not None:
                self._insert_event(conn, job_id, "error", {"error": error, "traceback": trace})
        return self.get_job(job_id)  # type: ignore[return-value]

    def cancel(self, job_id: str) -> Job:
        """Ask for cancellation. A running job is cancelled at its next check."""
        current = self.get_job(job_id)
        if current is None:
            raise StoreError(f"no job {job_id}")
        if current.terminal:
            return current
        try:
            return self.set_status(job_id, "cancelled")
        except StoreError:  # It ended at this very moment
            return self.get_job(job_id)  # type: ignore[return-value]

    def ended_before(self, moment: datetime) -> list[Job]:
        """Jobs that ended before this moment and were not deleted since."""
        with self._read() as conn:
            rows = conn.execute(
                "SELECT * FROM jobs WHERE finished_at < ? AND NOT EXISTS "
                "(SELECT 1 FROM events WHERE events.job_id = jobs.job_id AND kind = 'deleted') "
                "ORDER BY created_seq",
                (moment.astimezone(UTC).isoformat(timespec="milliseconds"),),
            ).fetchall()
        return [_job_from_row(row) for row in rows]

    def forget(self, job_id: str) -> None:
        """Remove the error texts of a job whose files were deleted, and log the deletion once."""
        job = self.get_job(job_id)
        if job is None:
            raise StoreError(f"no job {job_id}")
        with self._write() as conn:
            if job.error:
                conn.execute("UPDATE jobs SET error = ? WHERE job_id = ?", (error_kind(job.error), job_id))
            for seq, data in conn.execute(
                "SELECT seq, data FROM events WHERE job_id = ? AND kind IN ('status', 'error')", (job_id,)
            ).fetchall():
                told = json.loads(data)
                if told.get("error"):
                    kept = {k: v for k, v in told.items() if k != "traceback"}
                    kept["error"] = error_kind(told["error"])
                    conn.execute("UPDATE events SET data = ? WHERE seq = ?", (json.dumps(kept, sort_keys=True), seq))
            if not conn.execute("SELECT 1 FROM events WHERE job_id = ? AND kind = 'deleted'", (job_id,)).fetchone():
                self._insert_event(conn, job_id, "deleted", {})
        with self._read() as conn:
            conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")  # The write-ahead file still has the old pages

    def list_jobs(self, limit: int = 20, status: str | None = None) -> list[Job]:
        """Recent jobs, newest first — ``fr history``."""
        query = "SELECT * FROM jobs"
        values: list[Any] = []
        if status is not None:
            query += " WHERE status = ?"
            values.append(status)
        query += " ORDER BY created_seq DESC LIMIT ?"
        values.append(limit)
        with self._read() as conn:
            rows = conn.execute(query, values).fetchall()
        return [_job_from_row(row) for row in rows]

    def count_queued(self) -> int:
        with self._read() as conn:
            row = conn.execute(
                "SELECT COUNT(*) FROM jobs WHERE status IN ('queued', 'accepted')"
            ).fetchone()
        return int(row[0])

    def queue_position(self, job_id: str) -> int | None:
        """Where a job sits in line: 1 is next. None when it is not waiting.

        Order is ``created_seq`` (monotonic, so same-millisecond submits still
        order). Counts only jobs still ``queued``/``accepted`` — a running or
        finished job has left the line, and asks for its own position get None.
        """
        with self._read() as conn:
            row = conn.execute(
                "SELECT status, created_seq FROM jobs WHERE job_id = ?", (job_id,)
            ).fetchone()
            if row is None or row["status"] not in ("queued", "accepted"):
                return None
            mine = int(row["created_seq"])
            ahead = conn.execute(
                "SELECT COUNT(*) FROM jobs "
                "WHERE status IN ('queued', 'accepted') AND created_seq < ?",
                (mine,),
            ).fetchone()[0]
        return int(ahead) + 1

    def stage_durations_ms(self) -> dict[str, float]:
        """EWMA of each NTNRT stage's duration, from every ``done`` job's log.

        The ETA the progress model promises (SDD-001 §6.1) needs to know how
        long a stage takes *on this box*, not in the abstract. Stage events
        carry a cumulative ``elapsed_ms``; the per-stage duration is the
        difference between consecutive stages. An exponential moving average
        (alpha 0.3) over completed jobs keeps the estimate responsive to a
        changed machine without letting one slow job dominate.

        Returns ``{stage_name: ewma_ms}``; empty when no job has finished yet.
        """
        alpha = 0.3
        ewma: dict[str, float] = {}
        with self._read() as conn:
            job_ids = [
                row[0] for row in conn.execute(
                    "SELECT job_id FROM jobs WHERE status = 'done' ORDER BY created_seq"
                )
            ]
            for jid in job_ids:
                rows = conn.execute(
                    "SELECT data FROM events WHERE job_id = ? AND kind = 'stage' ORDER BY seq",
                    (jid,),
                ).fetchall()
                prev_ms = 0.0
                for (data_json,) in rows:
                    try:
                        data = json.loads(data_json)
                        elapsed = float(data.get("elapsed_ms", 0))
                        stage = str(data.get("stage", ""))
                    except (TypeError, ValueError):
                        continue
                    if not stage:
                        continue
                    duration = max(0.0, elapsed - prev_ms)
                    ewma[stage] = duration if stage not in ewma else (
                        alpha * duration + (1 - alpha) * ewma[stage]
                    )
                    prev_ms = elapsed
        return ewma

    def pending_redis_rebuild(self) -> list[str]:
        """Jobs the store says are queued but Redis may have lost.

        Used to rebuild queue state after a Redis restart (SDD-001 §4): the
        daemon re-enqueues these. Jobs whose status moved on are not included.
        """
        with self._read() as conn:
            rows = conn.execute(
                "SELECT job_id FROM jobs WHERE status IN ('queued', 'accepted') "
                "ORDER BY created_seq"
            ).fetchall()
        return [row[0] for row in rows]

    # -- events -------------------------------------------------------------------

    def append_event(self, job_id: str, kind: str, data: dict[str, Any]) -> Event:
        """One line in the job's log. Append-only: nothing edits this."""
        if self.get_job(job_id) is None:
            raise StoreError(f"no job {job_id}; events belong to jobs")
        with self._write() as conn:
            return self._insert_event(conn, job_id, kind, data)

    @staticmethod
    def _insert_event(conn: sqlite3.Connection, job_id: str, kind: str, data: dict[str, Any]) -> Event:
        now = _now()
        cursor = conn.execute(
            "INSERT INTO events (job_id, at, kind, data) VALUES (?, ?, ?, ?)",
            (job_id, now, kind, json.dumps(data, sort_keys=True)),
        )
        return Event(job_id=job_id, seq=int(cursor.lastrowid or 0), at=now, kind=kind, data=data)

    def events(self, job_id: str, after_seq: int = 0) -> list[Event]:
        """A job's log from ``after_seq`` on — the watcher's and audit's read."""
        with self._read() as conn:
            rows = conn.execute(
                "SELECT * FROM events WHERE job_id = ? AND seq > ? ORDER BY seq",
                (job_id, after_seq),
            ).fetchall()
        return [
            Event(
                job_id=row["job_id"],
                seq=int(row["seq"]),
                at=row["at"],
                kind=row["kind"],
                data=json.loads(row["data"]),
            )
            for row in rows
        ]

    def close(self) -> None:
        with self._lock:
            if self._shared is not None:
                self._shared.close()
                self._shared = None


_ALL_STATUSES = {"queued", "accepted", "running", "done", "refused", "failed", "cancelled"}

_SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
    job_id            TEXT PRIMARY KEY,
    status            TEXT NOT NULL,
    request_id        TEXT NOT NULL,
    text_fingerprint  TEXT NOT NULL,
    options           TEXT NOT NULL,          -- JSON snapshot, as submitted
    metadata          TEXT NOT NULL,          -- caller's labels, unchanged
    submitted_by      TEXT NOT NULL DEFAULT '',
    created_seq     INTEGER NOT NULL,         -- monotonic: same-millisecond jobs still order
    created_at        TEXT NOT NULL,
    updated_at        TEXT NOT NULL,
    started_at        TEXT,
    finished_at       TEXT,
    report_path       TEXT,
    error             TEXT,
    code_fingerprint  TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS jobs_status ON jobs (status, created_at);

CREATE TABLE IF NOT EXISTS events (
    seq   INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id  TEXT NOT NULL REFERENCES jobs (job_id),
    at      TEXT NOT NULL,
    kind    TEXT NOT NULL,
    data    TEXT NOT NULL                     -- JSON
);
CREATE INDEX IF NOT EXISTS events_job ON events (job_id, seq);
"""


def _job_from_row(row: sqlite3.Row) -> Job:
    return Job(
        job_id=row["job_id"],
        status=row["status"],
        request_id=row["request_id"],
        text_fingerprint=row["text_fingerprint"],
        options=json.loads(row["options"]),
        metadata=json.loads(row["metadata"]),
        submitted_by=row["submitted_by"],
        created_at=row["created_at"],
        created_seq=int(row["created_seq"]),
        updated_at=row["updated_at"],
        started_at=row["started_at"],
        finished_at=row["finished_at"],
        report_path=row["report_path"],
        error=row["error"],
        code_fingerprint=row["code_fingerprint"],
    )
