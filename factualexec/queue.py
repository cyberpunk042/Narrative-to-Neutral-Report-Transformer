"""The Redis queue: the fast lane in front of the store.

SDD-001 §4. Redis Streams with a consumer group give at-least-once delivery
and crash-reclaim; the SQLite store stays the source of truth, so a Redis
restart only costs queue state — the daemon rebuilds it from
``JobStore.pending_redis_rebuild()``.

Namespacing (decision 1 — this Redis is also the platform's cache plane):

- ``fr:queue:jobs``     the job stream
- ``fr:cache:*``        reserved for later consumers (auth/IdP, model probes)

This module never touches the Engine and never runs a job. It moves ids.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

try:
    import redis
    from redis.exceptions import RedisError
except ImportError as e:  # pragma: no cover - dependency guard
    raise ImportError(
        "The platform queue needs the redis package: pip install 'redis>=5'"
    ) from e

QUEUE_KEY = "fr:queue:jobs"
CONSUMER_GROUP = "fr-workers"


class QueueError(RuntimeError):
    """Redis is unreachable or answered something impossible."""


@dataclass(frozen=True)
class QueuedJob:
    """One entry pulled from the queue."""

    job_id: str
    stream_id: str


def _text(value: bytes | str) -> str:
    return value.decode() if isinstance(value, bytes) else str(value)


class RedisQueue:
    """Submit, pull, reclaim — nothing else.

    Args:
        redis_url: ``redis://host:port/db``. The client is lazy: constructing
            this does not connect, so config validation never hangs on a dead
            Redis and ``fr status`` can report health explicitly (SDD-001 §12).
    """

    def __init__(self, redis_url: str = "redis://127.0.0.1:6379/0") -> None:
        self.redis_url = redis_url
        self._client: redis.Redis | None = None

    @property
    def client(self) -> redis.Redis:
        if self._client is None:
            # socket_timeout must exceed the longest blocking read (claim's
            # block_ms, default 2s). redis-py defaults to 5s, which is fine for
            # the default, but a caller raising poll/block must not have the
            # socket die mid-block: 30s leaves room and still fails fast enough
            # for fr status to report health rather than hang.
            self._client = redis.Redis.from_url(
                self.redis_url, socket_timeout=30, socket_connect_timeout=5
            )
        return self._client

    def healthy(self) -> bool:
        """Is Redis answering? Called by ``fr status``; never raises."""
        try:
            return bool(self.client.ping())
        except RedisError:
            return False

    # -- produce ------------------------------------------------------------------

    def ensure_group(self) -> None:
        """Create the consumer group if missing (idempotent).

        ``id="0"``: a restarted daemon reclaims the group's pending entries
        (crashed workers' jobs), not just work arriving after this moment.
        ``mkstream=True`` so a claim on an empty queue works before the first
        submit. (fakeredis 2.42 orphans an mkstream group whose stream later
        gains entries — see tests/factualexec/test_queue.py; real Redis does
        not. The suite pins a fakeredis without that bug.)
        """
        try:
            self.client.xgroup_create(QUEUE_KEY, CONSUMER_GROUP, id="0", mkstream=True)
        except RedisError as e:
            # BUSYGROUP: the group exists — that is the desired state
            if "BUSYGROUP" not in str(e):
                raise QueueError(str(e)) from e

    def submit(self, job_id: str) -> str:
        """Enqueue one job id. Returns the stream entry id."""
        self.ensure_group()
        try:
            stream_id = self.client.xadd(QUEUE_KEY, {"job_id": job_id})
        except RedisError as e:
            raise QueueError(f"cannot enqueue {job_id}: {e}") from e
        return _text(stream_id)

    def queue_length(self) -> int:
        """Entries in the stream, including delivered-but-unacked ones."""
        try:
            return int(self.client.xlen(QUEUE_KEY))
        except RedisError as e:
            raise QueueError(str(e)) from e

    def pending_count(self) -> int:
        """Entries delivered to this group but not yet acknowledged."""
        try:
            info = self.client.xpending(QUEUE_KEY, CONSUMER_GROUP)
            return int((info or {}).get("pending", 0) or 0)
        except RedisError as e:
            raise QueueError(str(e)) from e

    # -- consume ------------------------------------------------------------------

    def claim(self, consumer: str, block_ms: int = 2000, count: int = 1,
              min_idle_ms: int = 30000) -> list[QueuedJob]:
        """
        Pull new work, or reclaim work a dead consumer never acked.

        Two sources, in order:
        1. **Reclaim** — entries delivered to any consumer of this group but not
           acknowledged for at least ``min_idle_ms`` (a crashed worker's job).
           ``XAUTOCLAIM`` moves them to this consumer; a plain pending read only
           ever returns *this* consumer's own entries, so it cannot reclaim a
           dead peer's work.
        2. **New work** — blocking up to ``block_ms`` for at least one.

        The caller runs the job and acknowledges it; an unacked entry is how a
        crash leaves a trace.
        """
        self.ensure_group()
        try:
            got: list[QueuedJob] = []
            # 1. Reclaim: idle, unacked entries from any consumer of the group.
            for stream_id, entry in self._autoclaim(consumer, min_idle_ms, count):
                job = self._queued(stream_id, entry)
                if job is not None:
                    got.append(job)
            if len(got) >= count:
                return got
            # 2. New work, blocking up to block_ms for at least one.
            for stream_id, entry in self._read_group(consumer, ">", count - len(got), block_ms):
                job = self._queued(stream_id, entry)
                if job is not None:
                    got.append(job)
            return got
        except RedisError as e:
            # A Redis restart (or a flushed db) takes the stream and its group with
            # it: XREADGROUP/XAUTOCLAIM then answer NOGROUP. The group is cheap to
            # recreate and the store is the source of truth, so recreate it once and
            # retry the claim; a second failure is real and is raised.
            if "NOGROUP" in str(e):
                self.ensure_group()
                try:
                    got = []
                    for stream_id, entry in self._autoclaim(consumer, min_idle_ms, count):
                        job = self._queued(stream_id, entry)
                        if job is not None:
                            got.append(job)
                    if len(got) < count:
                        for stream_id, entry in self._read_group(consumer, ">", count - len(got), block_ms):
                            job = self._queued(stream_id, entry)
                            if job is not None:
                                got.append(job)
                    return got
                except RedisError as retry:
                    raise QueueError(str(retry)) from retry
            raise QueueError(str(e)) from e

    def _autoclaim(
        self, consumer: str, min_idle_ms: int, count: int
    ) -> list[tuple[str, Any]]:
        """XAUTOCLAIM: take idle unacked entries from dead consumers.

        Returns (stream_id, fields) pairs. An entry with no job_id is skipped
        here and left for the caller's ack logic; autoclaim still moves it, so
        it does not block the group forever.
        """
        reply = self.client.xautoclaim(
            QUEUE_KEY, CONSUMER_GROUP, consumer, min_idle_time=min_idle_ms,
            start_id="0-0", count=count,
        )
        # XAUTOCLAIM replies [next_id, [entries...], [deleted...]] (or a 2-list
        # on some servers). Normalize through indices; the entries are the
        # second element when present.
        out: list[tuple[str, Any]] = []
        if not reply:
            return out
        entries = reply[1] if len(reply) > 1 else []
        if not isinstance(entries, list):
            return out
        for entry in entries:
            if not isinstance(entry, (list, tuple)) or len(entry) < 1:
                continue
            first = entry[0]
            if first is None:
                continue
            fields = entry[1] if len(entry) > 1 else {}
            out.append((_text(first), fields))
        return out

    def _read_group(
        self, consumer: str, start: str, count: int, block_ms: int | None = None
    ) -> list[tuple[str, Any]]:
        """One XREADGROUP, normalized to (stream_id, field_pairs) tuples.

        redis-py's reply types are loose (bytes | str | int | list); this pins
        them to what the queue actually reads, so the rest of the module stays
        typed. A corrupt entry (no job_id) is surfaced as an empty field list
        and acked away by the caller.
        """
        kwargs: dict[str, Any] = {"count": count}
        if block_ms is not None:
            kwargs["block"] = block_ms
        # Redis wants the pending read's start id as 0 (this consumer's PEL),
        # not the string "0" — a bare "0" string is an invalid stream id.
        stream_id: Any = 0 if start == "0" else start
        reply = self.client.xreadgroup(
            CONSUMER_GROUP, consumer, {QUEUE_KEY: stream_id}, **kwargs
        )
        out: list[tuple[str, Any]] = []
        for stream in reply or []:
            # Each stream reply is [stream_name, [entry, ...]]; redis-py types it
            # loosely, so normalize through indices rather than unpacking.
            entries = stream[1] if len(stream) > 1 else []
            if not isinstance(entries, list):
                continue
            for entry in entries:
                if not isinstance(entry, (list, tuple)) or len(entry) < 1:
                    continue
                stream_id = _text(entry[0])
                fields = entry[1] if len(entry) > 1 else {}
                out.append((stream_id, fields))
        return out

    def keep(self, consumer: str, stream_id: str) -> None:
        """Say that this consumer still works on an entry, so that nobody reclaims it.

        ``XCLAIM`` by its own consumer sets the idle time back to zero. An entry that
        was acknowledged meanwhile stays acknowledged.
        """
        try:
            self.client.xclaim(QUEUE_KEY, CONSUMER_GROUP, consumer, min_idle_time=0,
                               message_ids=[stream_id], justid=True)
        except RedisError as e:
            raise QueueError(str(e)) from e

    def acknowledge(self, *stream_ids: str) -> None:
        """Mark entries done so they leave the pending list."""
        if not stream_ids:
            return
        try:
            self.client.xack(QUEUE_KEY, CONSUMER_GROUP, *stream_ids)
        except RedisError as e:
            raise QueueError(str(e)) from e

    def requeue_lost(self, job_ids: list[str]) -> int:
        """Re-enqueue jobs the store says are waiting but Redis lost (SDD-001 §4).

        Called at daemon start after a Redis restart. Returns how many were
        re-enqueued. Jobs already in the stream are left alone — a job is
        never queued twice.
        """
        known = {job.job_id for job in self._in_stream()}
        added = 0
        for job_id in job_ids:
            if job_id not in known:
                self.submit(job_id)
                added += 1
        return added
    def _queued(self, stream_id: str, fields: Any) -> QueuedJob | None:
        data = {_text(k): _text(v) for k, v in _pairs(fields)}
        job_id = data.get("job_id")
        if not job_id:
            return None
        return QueuedJob(job_id=job_id, stream_id=stream_id)

    def _in_stream(self) -> list[QueuedJob]:
        try:
            entries = self.client.xrange(QUEUE_KEY)
        except RedisError as e:
            raise QueueError(str(e)) from e
        out = []
        for entry in entries or []:
            if not isinstance(entry, (list, tuple)) or len(entry) < 1:
                continue
            first = entry[0]
            if first is None:
                continue
            fields = entry[1] if len(entry) > 1 else {}
            job = self._queued(_text(first), fields)
            if job is not None:
                out.append(job)
        return out

    def close(self) -> None:
        if self._client is not None:
            self._client.close()
            self._client = None


def _pairs(fields: Any) -> list[tuple[Any, Any]]:
    """Field/value pairs from a stream entry.

    redis-py hands back a dict ({b'job_id': b'...'}); older/other shapes are a
    flat [k, v, ...] list or [[k, v], ...]. All three are accepted so the queue
    works against real Redis and any test double.
    """
    if isinstance(fields, dict):
        return list(fields.items())
    if not fields:
        return []
    if isinstance(fields[0], (list, tuple)):
        return [(a, b) for a, b in fields]
    return [(fields[i], fields[i + 1]) for i in range(0, len(fields), 2)]
