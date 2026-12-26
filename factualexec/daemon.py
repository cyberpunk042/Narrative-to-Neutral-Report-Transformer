"""The daemon: ``fr serve``. One process that owns the store, the queue and
the worker pool, and rebuilds queue state from the store at startup (SDD-001
§4, §8).

Workers run in threads here, not processes: the Engine builds its language
model once per process and ``_ENGINES`` is keyed per worker id, so each thread
gets its own Engine and its own spaCy memory. (A future multi-process pool is
an operator decision; the queue contract — at-least-once, reclaim — already
supports it, because it never assumes one process.)
"""

from __future__ import annotations

import logging
import signal
import threading
from pathlib import Path

from factualexec.config import Config
from factualexec.deletion import delete_old
from factualexec.queue import RedisQueue
from factualexec.store import JobStore
from factualexec.worker import WorkerState, worker_loop

log = logging.getLogger("factualexec")
DELETE_EVERY_SECONDS = 3600


class Daemon:
    """Runs until stopped. ``run()`` blocks; ``stop()`` asks it to wind down."""

    def __init__(self, config: Config) -> None:
        self.config = config
        self.store = JobStore(config.store.data_dir)
        self.queue = RedisQueue(config.queue.redis_url)
        self.reports_dir = Path(config.store.data_dir).expanduser() / "reports"
        self._stop = threading.Event()
        self._threads: list[threading.Thread] = []
        self._states: dict[str, WorkerState] = {}

    def stop(self) -> None:
        self._stop.set()

    def running(self) -> bool:
        return not self._stop.is_set()

    def rebuild_queue(self) -> int:
        """Re-enqueue jobs the store says are waiting but Redis may have lost."""
        pending = self.store.pending_redis_rebuild()
        return self.queue.requeue_lost(pending) if pending else 0

    def run(self) -> None:
        """Start the workers and block until stopped."""
        self.rebuild_queue()
        for i in range(self.config.queue.workers):
            worker_id = f"worker-{i}"
            thread = threading.Thread(
                target=self._worker, args=(worker_id,), name=worker_id, daemon=True
            )
            thread.start()
            self._threads.append(thread)
        if self.config.store.delete_automatically:
            threading.Thread(target=self._delete_hourly, name="deletion", daemon=True).start()
        # Wait for the stop signal (or for every worker to end on its own).
        while not self._stop.is_set() and any(t.is_alive() for t in self._threads):
            self._stop.wait(timeout=0.5)
        for thread in self._threads:
            thread.join(timeout=5)
        self.store.close()
        self.queue.close()

    def _delete_hourly(self) -> None:
        """Delete old reports at the start and then every hour. A failure is told, and tried again."""
        # A store of its own: the workers' is closed when they stop
        store = JobStore(self.config.store.data_dir)
        while self.running():
            try:
                done = delete_old(store, self.reports_dir, self.config.store.report_retention_days)
                if done.failed:
                    log.error("The files of %d old job(s) could not be deleted", done.failed)
            except Exception as e:  # Whatever it is, the reports must go on, and the next try may succeed
                log.error("Old reports were not deleted: %s", type(e).__name__)
            self._stop.wait(DELETE_EVERY_SECONDS)

    def _worker(self, worker_id: str) -> None:
        self._states[worker_id] = worker_loop(
            self.store, self.queue, self.config, worker_id, self.reports_dir,
            running=self.running,
        )

    def install_signal_handlers(self) -> None:
        """SIGINT/SIGTERM ask the daemon to wind down between jobs."""
        def handler(signum: int, frame: object) -> None:
            self.stop()

        signal.signal(signal.SIGINT, handler)
        signal.signal(signal.SIGTERM, handler)
