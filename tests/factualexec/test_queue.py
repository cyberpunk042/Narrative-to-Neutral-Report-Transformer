"""Tests for the platform Redis queue (SDD-001 B1).

The queue contract (submit / claim / acknowledge / requeue) is verified against
a **real Redis** when one is reachable (``REDIS_URL``), because fakeredis 2.41/
2.42 has a non-deterministic bug where XREADGROUP cannot see a consumer group
that XINFO GROUPS reports — an orphaned-group artifact of the test double, not
of the code under test. Without a real Redis, the stream-semantics tests skip
with a clear message; the parts that do not need stream semantics (URL
handling, health reporting, namespacing constants) run always.

The SQLite store is the source of truth (SDD-001 §4) and is fully tested in
test_store.py; a Redis restart only costs queue state, which the daemon
rebuilds from ``JobStore.pending_redis_rebuild()``.
"""

from __future__ import annotations

import os

import pytest

from factualexec.queue import CONSUMER_GROUP, QUEUE_KEY, QueuedJob, RedisQueue

REDIS_URL = os.environ.get("REDIS_URL", "")
requires_redis = pytest.mark.skipif(
    not REDIS_URL, reason="set REDIS_URL=redis://host:port/db to run queue contract tests"
)


@pytest.fixture()
def queue() -> RedisQueue:
    q = RedisQueue(REDIS_URL or "redis://127.0.0.1:6379/0")
    # Each test gets a clean stream so tests never depend on each other's jobs.
    try:
        q.client.delete(QUEUE_KEY)
    except Exception:
        pass
    yield q
    q.close()


# -- always runnable -------------------------------------------------------------


def test_namespacing_constants() -> None:
    """The queue lives under fr:queue:*, leaving fr:cache:* for the cache plane."""
    assert QUEUE_KEY == "fr:queue:jobs"
    assert CONSUMER_GROUP == "fr-workers"
    assert QUEUE_KEY.startswith("fr:queue")


def test_healthy_false_on_dead_redis() -> None:
    q = RedisQueue("redis://127.0.0.1:1/0")  # nothing listens on port 1
    assert q.healthy() is False
    q.close()


def test_lazy_client_does_not_connect() -> None:
    """Constructing with a dead URL must not raise: fr status reports health."""
    q = RedisQueue("redis://127.0.0.1:1/0")
    assert q._client is None
    q.close()


# -- contract, against a real Redis ------------------------------------------------


@requires_redis
def test_submit_and_claim(queue: RedisQueue) -> None:
    stream_id = queue.submit("job_1")
    assert stream_id
    got = queue.claim("w1", block_ms=0)
    assert [j.job_id for j in got] == ["job_1"]
    assert got[0].stream_id == stream_id
    queue.acknowledge(stream_id)
    assert queue.pending_count() == 0


@requires_redis
def test_claim_blocks_and_returns_empty(queue: RedisQueue) -> None:
    assert queue.claim("w1", block_ms=50) == []


@requires_redis
def test_unacked_entry_is_reclaimable(queue: RedisQueue) -> None:
    """A worker that pulled and died: another worker reclaims the entry.

    XAUTOCLAIM only moves entries idle at least min_idle_ms, so the test uses a
    tiny threshold and a brief wait rather than the production 30s.
    """
    import time

    queue.submit("job_1")
    first = queue.claim("worker-a", block_ms=0)
    assert len(first) == 1
    # worker-a "dies" — never acks. Let the entry go idle, then worker-b reclaims.
    time.sleep(0.05)
    second = queue.claim("worker-b", block_ms=0, min_idle_ms=10)
    assert [j.job_id for j in second] == ["job_1"]
    queue.acknowledge(*(j.stream_id for j in second))
    assert queue.pending_count() == 0


@requires_redis
def test_requeue_lost_skips_already_queued(queue: RedisQueue) -> None:
    queue.submit("job_1")
    added = queue.requeue_lost(["job_1", "job_2"])
    assert added == 1  # job_1 already in the stream; job_2 re-enqueued
    ids = {j.job_id for j in queue._in_stream()}
    assert ids == {"job_1", "job_2"}


@requires_redis
def test_requeue_lost_empty(queue: RedisQueue) -> None:
    assert queue.requeue_lost([]) == 0


@requires_redis
def test_healthy(queue: RedisQueue) -> None:
    assert queue.healthy() is True


@requires_redis
def test_group_is_idempotent(queue: RedisQueue) -> None:
    queue.ensure_group()
    queue.ensure_group()  # BUSYGROUP must not raise
    queue.submit("job_1")
    assert queue.queue_length() == 1


@requires_redis
def test_queued_job_shape(queue: RedisQueue) -> None:
    queue.submit("job_x")
    got = queue.claim("w1", block_ms=0)
    assert isinstance(got[0], QueuedJob)
    assert got[0].job_id == "job_x"


@requires_redis
def test_claim_survives_a_lost_group(queue: RedisQueue) -> None:
    """A Redis restart (or flush) takes the stream and its group with it.

    The first claim then answers NOGROUP. The queue recreates the group and
    retries, so the daemon keeps moving instead of dying on a transient Redis
    state (the store is the source of truth; the queue is rebuildable).
    """
    queue.submit("job_1")
    assert queue.claim("w1", block_ms=0)[0].job_id == "job_1"
    # Simulate the loss: delete the stream AND its consumer group.
    queue.client.delete(QUEUE_KEY)
    # The next claim must not raise NOGROUP; it recreates the group and returns
    # empty (the job is gone with the stream — the daemon's rebuild re-enqueues
    # it from the store, which is the contract).
    assert queue.claim("w1", block_ms=50) == []
    # And the queue works again afterwards.
    queue.submit("job_2")
    assert queue.claim("w1", block_ms=0)[0].job_id == "job_2"


@requires_redis
def test_a_kept_claim_is_not_taken_over(queue: RedisQueue) -> None:
    import time

    queue.submit("job_long")
    job = queue.claim("w1", block_ms=100)[0]
    time.sleep(0.2)
    queue.keep("w1", job.stream_id)
    assert queue.claim("w2", block_ms=10, min_idle_ms=150) == []
    time.sleep(0.2)
    assert [j.job_id for j in queue.claim("w2", block_ms=10, min_idle_ms=150)] == ["job_long"]


@requires_redis
def test_keeping_a_finished_job_does_not_bring_it_back(queue: RedisQueue) -> None:
    queue.submit("job_ended")
    job = queue.claim("w1", block_ms=100)[0]
    queue.acknowledge(job.stream_id)
    queue.keep("w1", job.stream_id)
    assert queue.pending_count() == 0
