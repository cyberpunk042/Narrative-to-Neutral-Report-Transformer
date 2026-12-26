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
from factualexec.config import (
    AuthConfig,
    Config,
    LLMConfig,
    QueueConfig,
    StoreConfig,
    TelemetryConfig,
)
from factualexec.daemon import Daemon
from factualexec.store import JobStore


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
        queue=QueueConfig(workers=2, redis_url="redis://unused", poll_ms=0, pool="threads"),
        llm=LLMConfig(),
        store=StoreConfig(data_dir=str(tmp_path)),
        auth=AuthConfig(),
        telemetry=TelemetryConfig(),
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

    def fake_worker_loop(store, queue, cfg, worker_id, reports_dir, running=None):  # noqa: ANN001
        started.append(worker_id)
        # Keep going while the daemon is running; the stop_event is a backstop.
        while running is None or running():
            if stop_event.is_set():
                break
            threading.Event().wait(0.05)
        return daemon_mod.WorkerState(worker_id=worker_id)

    monkeypatch.setattr(daemon_mod, "worker_loop", fake_worker_loop)
    monkeypatch.setattr(daemon_mod, "prepare", lambda worker_id: None)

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


def test_real_worker_loop_processes_a_job(config: Config, tmp_path: Path) -> None:
    """Regression: the real worker_loop must actually pull and run a job.

    The daemon test above uses a fake worker loop, so it cannot catch a worker
    that never processes anything (an inverted running/stop check once made the
    real loop return immediately). This drives the real worker_loop against a
    real queue with one job and a stub Engine, and asserts the job runs.
    """
    # A real Redis if one is reachable; otherwise skip — this test is about the
    # real queue, not a double.
    import os
    import threading

    import factualexec.worker as w
    from factualexec.queue import RedisQueue

    url = os.environ.get("REDIS_URL", "")
    if not url:
        import pytest

        pytest.skip("set REDIS_URL to run the real-worker-loop regression")

    queue = RedisQueue(url)
    queue.client.delete(w.QUEUE_KEY if hasattr(w, "QUEUE_KEY") else "fr:queue:jobs")
    store = JobStore(tmp_path)
    store.create_job(
        job_id="job_loop", request_id="r", text_fingerprint="x",
        options={"mode": "report"}, metadata={"_payload_path": ""},
    )
    queue.submit("job_loop")

    class StubEngine:
        def set_progress_hook(self, hook):  # noqa: ANN001
            pass

        def run(self, text, options, metadata, request_id):  # noqa: ANN001, ARG002
            class Result:
                status = type("S", (), {"value": "success"})()

            class Rec:
                code = "sha256:c"
                writing_models: list = []

            class R:
                result = Result()
                record = Rec()

                def to_json(self):  # noqa: ANN002
                    return "{}"

            return R()

    w._ENGINES["loop-worker"] = StubEngine()

    running = threading.Event()
    running.set()  # keep going
    result: list = []

    def run_one():
        # running() True once, then False: process exactly one job and stop.
        calls = {"n": 0}

        def once():
            calls["n"] += 1
            return calls["n"] <= 1

        result.append(w.worker_loop(store, queue, config, "loop-worker", tmp_path / "r", running=once))

    t = threading.Thread(target=run_one)
    t.start()
    t.join(timeout=15)
    assert not t.is_alive(), "worker_loop did not return — it is not processing"
    job = store.get_job("job_loop")
    assert job is not None and job.status == "done", f"job did not run: {job and job.status}"
    store.close()
    queue.close()
