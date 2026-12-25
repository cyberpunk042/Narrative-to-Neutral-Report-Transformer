"""Tests for the platform daemon (SDD-001 B2).

The daemon's bookkeeping — rebuild-on-start, worker pool sizing, stop — is
tested with a fake queue and a fake worker loop, so no Redis and no Engine are
needed. The real queue contract is B1's, tested against real Redis when set.
"""

from __future__ import annotations

import threading
from pathlib import Path

import pytest

import factualexec.daemon as daemon_mod
from factualexec.config import Config, LLMConfig, QueueConfig, StoreConfig
from factualexec.daemon import Daemon


class FakeQueue:
    def __init__(self) -> None:
        self.requeued: list[list[str]] = []
        self.closed = False

    def requeue_lost(self, job_ids: list[str]) -> int:
        self.requeued.append(job_ids)
        return len(job_ids)

    def close(self) -> None:
        self.closed = True


@pytest.fixture()
def config(tmp_path: Path) -> Config:
    return Config(
        queue=QueueConfig(workers=2, redis_url="redis://unused", poll_ms=0),
        llm=LLMConfig(),
        store=StoreConfig(data_dir=str(tmp_path)),
    )


def test_rebuild_queue_asks_for_pending(config: Config, tmp_path: Path) -> None:
    daemon = Daemon(config)
    fake = FakeQueue()
    daemon.queue = fake  # type: ignore[assignment]
    # The store has no pending jobs in a fresh dir, so nothing is requeued.
    added = daemon.rebuild_queue()
    assert added == 0
    daemon.store.close()


def test_rebuild_queue_with_pending(config: Config, tmp_path: Path) -> None:
    daemon = Daemon(config)
    fake = FakeQueue()
    daemon.queue = fake  # type: ignore[assignment]
    daemon.store.create_job(
        job_id="job_1", request_id="r", text_fingerprint="x", options={}, metadata={}
    )
    added = daemon.rebuild_queue()
    assert added == 1
    assert fake.requeued == [["job_1"]]
    daemon.store.close()


def test_run_starts_workers_and_stops(config: Config, tmp_path: Path, monkeypatch) -> None:
    """run() starts `workers` threads and returns after stop()."""
    daemon = Daemon(config)
    fake = FakeQueue()
    daemon.queue = fake  # type: ignore[assignment]
    started: list[str] = []
    stop_event = threading.Event()

    def fake_worker_loop(store, queue, cfg, worker_id, reports_dir, stop=None):  # noqa: ANN001
        started.append(worker_id)
        # Wait until the daemon asks us to stop, then return.
        while stop is None or not stop():
            if stop_event.is_set():
                break
            threading.Event().wait(0.05)
        return daemon_mod.WorkerState(worker_id=worker_id)

    monkeypatch.setattr(daemon_mod, "worker_loop", fake_worker_loop)

    def stop_soon() -> None:
        import time

        time.sleep(0.3)
        daemon.stop()
        stop_event.set()

    t = threading.Thread(target=stop_soon)
    t.start()
    daemon.run()
    t.join()
    assert sorted(started) == ["worker-0", "worker-1"]
    assert fake.closed  # queue closed on shutdown


def test_stop_is_idempotent(config: Config) -> None:
    daemon = Daemon(config)
    daemon.stop()
    daemon.stop()
    assert not daemon.running()
    daemon.store.close()
