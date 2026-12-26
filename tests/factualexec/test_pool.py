"""The workers as processes: a real daemon, a real Redis, the real Engine, and real kills."""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import time
from collections.abc import Callable, Iterator
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

import factualexec.daemon as daemon_mod
from factualexec.config import ConfigError, QueueConfig, load_config
from factualexec.daemon import pool_of
from factualexec.queue import QueuedJob, RedisQueue
from factualexec.store import JobStore
from factualexec.submit import submit
from factualexec.worker import MAX_STARTS, run_job

REDIS = os.environ.get("REDIS_URL", "")
TEXT = "Officer Greg Hanson grabbed my arm on Monday."


def _wait(what: Callable[[], Any], seconds: float = 40) -> Any:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if found := what():
            return found
        time.sleep(0.05)
    raise AssertionError("It did not happen in time")


def _children(pid: int) -> list[int]:
    """The workers of a daemon. Python's own helper process does not count."""
    found = []
    for folder in Path("/proc").glob("[0-9]*"):
        try:
            parent = int((folder / "stat").read_text().rsplit(")", 1)[1].split()[1])
            if parent == pid and b"spawn_main" in (folder / "cmdline").read_bytes():
                found.append(int(folder.name))
        except (OSError, IndexError):
            continue
    return sorted(found)


def _ended(pid: int) -> bool:
    try:
        return Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[0] == "Z"
    except OSError:
        return True


@pytest.fixture()
def daemon(tmp_path: Path) -> Iterator[SimpleNamespace]:
    if not REDIS or not Path("/proc").exists():
        pytest.skip("needs REDIS_URL and Linux")
    settings = tmp_path / "config.toml"
    settings.write_text(
        f'[queue]\nredis_url = "{REDIS}"\nworkers = 2\npool = "processes"\npoll_ms = 100\n'
        f'[store]\ndata_dir = "{tmp_path / "data"}"\n', encoding="utf-8"
    )
    config = load_config(settings)
    queue = RedisQueue(REDIS)
    queue.client.delete("fr:queue:jobs")
    store = JobStore(tmp_path / "data")
    process = subprocess.Popen(
        [sys.executable, "-c", "from factualexec.cli import main; raise SystemExit(main())",
         "--config", str(settings), "serve"],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
    )

    def make() -> str:
        job_id = submit(store, queue, config, TEXT, {"mode": "report"}, submitted_by="test")
        _wait(lambda: (job := store.get_job(job_id)) and job.terminal)
        job = store.get_job(job_id)
        assert job is not None
        return job.status

    try:
        yield SimpleNamespace(process=process, make=make, pid=process.pid)
    finally:
        process.kill()
        process.communicate()
        queue.client.delete("fr:queue:jobs")
        queue.close()


def test_each_worker_is_a_process_and_they_stop_with_the_daemon(daemon: SimpleNamespace) -> None:
    assert daemon.make() == "done"
    workers = _children(daemon.pid)
    assert len(workers) == 2
    daemon.process.send_signal(signal.SIGTERM)
    out, _ = daemon.process.communicate(timeout=10)
    assert daemon.process.returncode == 0 and "2 worker(s), as processes" in out and "stopped" in out
    assert all(_ended(pid) for pid in workers)


def test_a_worker_that_crashes_is_replaced(daemon: SimpleNamespace) -> None:
    """The memory of the computer ran out, or a library crashed. The other reports go on."""
    first = _wait(lambda: len(found := _children(daemon.pid)) == 2 and found)
    for pid in first:
        os.kill(pid, signal.SIGKILL)
    _wait(lambda: len([pid for pid in _children(daemon.pid) if pid not in first]) == 2)
    assert daemon.make() == "done"


def test_no_worker_outlives_a_daemon_that_was_killed(daemon: SimpleNamespace) -> None:
    assert daemon.make() == "done"
    workers = _children(daemon.pid)
    os.kill(daemon.pid, signal.SIGKILL)
    _wait(lambda: all(_ended(pid) for pid in workers), seconds=10)


def test_a_text_that_kills_its_workers_is_given_up(tmp_path: Path) -> None:
    store = JobStore(tmp_path)
    store.create_job(job_id="job_1", request_id="r", text_fingerprint="x", options={}, metadata={})
    for _ in range(MAX_STARTS):
        store.set_status("job_1", "running", started=True)  # And then its worker was gone
    acknowledged: list[str] = []
    queue = SimpleNamespace(acknowledge=acknowledged.append)
    status = run_job(store, queue, QueuedJob("job_1", "1-0"), "w", load_config(), tmp_path)  # type: ignore[arg-type]
    job = store.get_job("job_1")
    assert status == "failed" and job is not None and job.status == "failed"
    assert "3 times" in (job.error or "") and acknowledged == ["1-0"]


@pytest.mark.parametrize(("flag", "asked", "pool"), [
    (None, "auto", "processes"),   # An ordinary Python, or an unlocked one where spaCy turns the lock on again
    (1, "auto", "processes"),
    (0, "auto", "threads"),        # PYTHON_GIL=0
    (0, "processes", "processes"),
    (None, "threads", "threads"),
])
def test_the_pool_suits_the_python(monkeypatch: pytest.MonkeyPatch, flag: int | None, asked: str, pool: str) -> None:
    monkeypatch.setattr(daemon_mod.sys, "flags", SimpleNamespace(gil=flag))
    assert pool_of(replace(load_config(), queue=QueueConfig(pool=asked))) == pool


def test_an_unknown_pool_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    path.write_text('[queue]\npool = "fibers"\n', encoding="utf-8")
    with pytest.raises(ConfigError, match="auto, processes, threads"):
        load_config(path)


def test_the_settings_can_cross_to_another_process() -> None:
    import pickle

    config = load_config()
    assert pickle.loads(pickle.dumps(config)) == config
