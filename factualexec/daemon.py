"""The daemon: ``fr serve``. One process that owns the worker pool, and
rebuilds queue state from the store at startup (SDD-001 §4, §8).

**What computes and what waits are kept apart.** Making a report computes all
the time, and an ordinary Python computes in one thread at a time only. So each
worker is a process of its own there. On a free-threaded Python that runs
without its lock, workers are threads: nearly the same speed, in half the
memory. What mostly waits (renewing claims, deleting, HTTP) is threads always.

Until 0.14.0 the workers were threads everywhere, and three of them made about
half the reports that one makes (``docs/PERFORMANCE.md``).
"""

from __future__ import annotations

import logging
import multiprocessing
import signal
import sys
import threading
import time
from dataclasses import dataclass
from multiprocessing.connection import Connection
from multiprocessing.context import SpawnProcess
from pathlib import Path

from factualexec.config import Config
from factualexec.deletion import delete_old
from factualexec.queue import RedisQueue
from factualexec.store import JobStore
from factualexec.worker import WorkerState, prepare, worker_loop

log = logging.getLogger("factualexec")
DELETE_EVERY_SECONDS = 3600
# How long a worker may take to stop. Its report is made again after the next start
STOP_SECONDS = 5.0
# Before a worker that crashed is replaced, so that a broken installation does not keep the computer busy
REPLACE_SECONDS = 3.0


def pool_of(config: Config) -> str:
    """"processes" or "threads": what the settings say, or what suits this Python."""
    if config.queue.pool != "auto":
        return config.queue.pool
    # spaCy does not say that it can do without the lock, so Python turns it on again when spaCy
    # is loaded, unless it was told not to (PYTHON_GIL=0). Then only are threads of use.
    return "threads" if getattr(sys.flags, "gil", None) == 0 else "processes"


def _worker_process(config: Config, worker_id: str, stop: Connection) -> None:
    """One worker, in a process of its own."""
    # Ctrl-C reaches every process of the terminal. The daemon decides when a worker stops
    signal.signal(signal.SIGINT, signal.SIG_IGN)

    def running() -> bool:
        # Nothing is ever sent. The daemon closes its end, and so does the system if the daemon dies
        return not stop.poll()

    store = JobStore(config.store.data_dir)
    queue = RedisQueue(config.queue.redis_url)
    prepare(worker_id)
    worker_loop(store, queue, config, worker_id, _reports_dir(config), running=running)


def _reports_dir(config: Config) -> Path:
    return Path(config.store.data_dir).expanduser() / "reports"


@dataclass
class _Worker:
    process: SpawnProcess
    stop: Connection


class Daemon:
    """Runs until stopped. ``run()`` blocks; ``stop()`` asks it to wind down."""

    def __init__(self, config: Config) -> None:
        self.config = config
        self.store = JobStore(config.store.data_dir)
        self.queue = RedisQueue(config.queue.redis_url)
        self.reports_dir = _reports_dir(config)
        self.pool = pool_of(config)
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
        if self.config.store.delete_automatically:
            threading.Thread(target=self._delete_hourly, name="deletion", daemon=True).start()
        try:
            if self.pool == "processes":
                self._run_processes()
            else:
                self._run_threads()
        finally:
            self.stop()
            self.store.close()
            self.queue.close()

    def _run_processes(self) -> None:
        workers: dict[str, _Worker] = {}
        try:
            for worker_id in self._worker_ids():
                workers[worker_id] = self._start_process(worker_id)
            while not self._stop.wait(timeout=0.5):
                for worker_id, worker in workers.items():
                    code = worker.process.exitcode
                    if code is None:
                        continue
                    if code >= 0:
                        # Its traceback is in the log: Redis or the store is away. Whoever started the
                        # daemon starts it again, and that rebuilds the queue
                        raise RuntimeError(f"{worker_id} ended with exit code {code}")
                    log.error("%s was killed by signal %d. A new one takes its place", worker_id, -code)
                    worker.stop.close()
                    if not self._stop.wait(REPLACE_SECONDS):
                        workers[worker_id] = self._start_process(worker_id)
        finally:
            for worker in workers.values():
                worker.stop.close()
            deadline = time.monotonic() + STOP_SECONDS
            for worker in workers.values():
                worker.process.join(timeout=max(0.0, deadline - time.monotonic()))
                if worker.process.exitcode is None:
                    worker.process.kill()
                    worker.process.join()

    def _start_process(self, worker_id: str) -> _Worker:
        # Not "fork": a copy of a process that has threads can stand still forever
        context = multiprocessing.get_context("spawn")
        theirs, ours = context.Pipe(duplex=False)
        process = context.Process(
            target=_worker_process, args=(self.config, worker_id, theirs), name=worker_id, daemon=True
        )
        process.start()
        theirs.close()
        return _Worker(process, ours)

    def _worker_ids(self) -> list[str]:
        return [f"worker-{i}" for i in range(self.config.queue.workers)]

    def _run_threads(self) -> None:
        for worker_id in self._worker_ids():
            thread = threading.Thread(
                target=self._worker, args=(worker_id,), name=worker_id, daemon=True
            )
            thread.start()
            self._threads.append(thread)
        # Wait for the stop signal (or for every worker to end on its own).
        while not self._stop.is_set() and any(t.is_alive() for t in self._threads):
            self._stop.wait(timeout=0.5)
        deadline = time.monotonic() + STOP_SECONDS
        for thread in self._threads:
            thread.join(timeout=max(0.0, deadline - time.monotonic()))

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
        prepare(worker_id)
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
