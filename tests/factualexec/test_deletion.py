"""Deleting: what a person wrote is gone from this computer, and only what happened when stays."""

from __future__ import annotations

import sqlite3
import threading
import time
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from factualexec.api_v1 import SCHEMA_FILE
from factualexec.cli import main
from factualexec.config import ConfigError, load_config
from factualexec.daemon import Daemon
from factualexec.deletion import delete_job, delete_old
from factualexec.queue import QueuedJob
from factualexec.store import JobStore, StoreError
from factualexec.telemetry import build_spans
from factualexec.worker import run_job
from tests.factualexec.test_api_v1 import SIGNED_IN, TEXT, Platform, fits, platform

__all__ = ["platform"]  # The fixture
LATER = -1  # "Older than minus one day" is everything that ended


def on_disk(platform: Platform, word: str) -> list[str]:
    """Every file of the platform that holds this word, the database and its side files too."""
    return [file.name for file in platform.reports.parent.rglob("*") if file.is_file()
            and word.encode() in file.read_bytes()]


def delete(platform: Platform, job_id: str) -> Any:
    return platform.client.delete(f"/api/v1/jobs/{job_id}", headers=SIGNED_IN)


def test_nothing_of_the_text_stays(platform: Platform) -> None:
    job_id = platform.submit(text=TEXT, details="separate").get_json()["job_id"]
    assert platform.work(job_id) == "done"
    assert len(on_disk(platform, "Hanson")) == 2  # The narrative and the list of names
    before = platform.get(f"/jobs/{job_id}/events").get_json()["events"]

    answer = delete(platform, job_id)

    assert answer.status_code == 200
    fits("Job", answer.get_json())
    assert list(platform.reports.iterdir()) == []
    for word in ("Hanson", "4821", "Elm Street", "grabbed"):
        assert on_disk(platform, word) == []
    for part in ("report", "text", "details"):
        assert platform.get(f"/jobs/{job_id}/{part}").status_code == 410, part
    log = platform.get(f"/jobs/{job_id}/events")
    fits("Log", log.get_json())
    assert log.get_json()["events"][:-1] == before
    assert log.get_json()["events"][-1]["kind"] == "deleted"


def test_twice_is_no_error_and_an_unknown_job_is(platform: Platform) -> None:
    job_id = platform.submit(text=TEXT).get_json()["job_id"]
    platform.work(job_id)
    assert [delete(platform, job_id).status_code for _ in range(2)] == [200, 200]
    kinds = [e["kind"] for e in platform.get(f"/jobs/{job_id}/events").get_json()["events"]]
    assert kinds.count("deleted") == 1
    assert delete(platform, "x").status_code == 404


def test_the_words_of_an_error_go_too(platform: Platform, monkeypatch: pytest.MonkeyPatch) -> None:
    def broken(_worker_id: str) -> Any:
        raise RuntimeError(f"cannot read '{'Hanson' * 400}'")  # Long: over several pages of the database

    connect = sqlite3.connect

    def like_other_builds(*args: Any, **kwargs: Any) -> sqlite3.Connection:
        """Some builds of SQLite overwrite what is deleted, others do not unless they are asked to."""
        conn = connect(*args, **kwargs)
        conn.execute("PRAGMA secure_delete = OFF")
        return conn

    monkeypatch.setattr(sqlite3, "connect", like_other_builds)
    monkeypatch.setattr("factualexec.worker._engine_for", broken)
    job_id = platform.submit(text=TEXT).get_json()["job_id"]
    assert platform.work(job_id) == "failed"
    assert any(name.startswith("jobs.sqlite") for name in on_disk(platform, "Hanson"))
    store = JobStore(platform.config.store.data_dir)
    job = store.get_job(job_id)
    assert job is not None
    assert "Hanson" not in str(build_spans(store, job, store.events(job_id)))  # Never sent to a collector

    delete(platform, job_id)

    assert on_disk(platform, "Hanson") == []
    job = store.get_job(job_id)
    assert job is not None and job.error == "RuntimeError"
    store.close()


def test_a_job_that_waits_is_never_run(platform: Platform) -> None:
    job_id = platform.submit(text=TEXT).get_json()["job_id"]
    assert delete(platform, job_id).get_json()["status"] == "cancelled"
    assert platform.work(job_id) == "cancelled"
    assert on_disk(platform, "Hanson") == []


@pytest.mark.parametrize("moment", ["before the text is read", "while the Engine works", "while the report is saved"])
def test_a_job_that_runs_leaves_nothing(platform: Platform, monkeypatch: pytest.MonkeyPatch, moment: str) -> None:
    from factualexec import worker

    job_id = platform.submit(text=TEXT, details="separate").get_json()["job_id"]
    name = {"before": "_text_of", "while the E": "_options_for", "while the r": "_write_report"}[
        next(k for k in ("before", "while the E", "while the r") if moment.startswith(k))]
    real = getattr(worker, name)

    def interrupted(*args: Any) -> Any:
        delete(platform, job_id)
        return real(*args)

    monkeypatch.setattr(worker, name, interrupted)
    assert platform.work(job_id) == "cancelled"
    assert on_disk(platform, "Hanson") == []
    assert list(platform.reports.iterdir()) == []


def test_an_ended_job_never_runs_again(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The check and the change are one step: here the job ends between the two."""
    store = JobStore(tmp_path)
    store.create_job("job_1", "r", "x", {})
    old = store.get_job("job_1")
    store.cancel("job_1")
    with monkeypatch.context() as patch:
        patch.setattr(store, "get_job", lambda _id: old)
        with pytest.raises(StoreError, match="ended meanwhile"):
            store.set_status("job_1", "running")
    job = store.get_job("job_1")
    assert job is not None and job.status == "cancelled"
    store.close()


def test_old_ones_are_deleted_and_the_others_stay(platform: Platform) -> None:
    ended, waiting = (platform.submit(text=TEXT).get_json()["job_id"] for _ in range(2))
    platform.work(ended)
    store = JobStore(platform.config.store.data_dir)
    assert delete_old(store, platform.reports, 1).reports == 0
    done = delete_old(store, platform.reports, LATER)
    assert (done.reports, done.narratives, done.unknown, done.failed) == (1, 1, 0, 0)
    assert [file.name for file in platform.reports.iterdir()] == [f"{waiting}.input.txt"]
    assert delete_old(store, platform.reports, LATER).reports == 0
    store.close()


def test_one_file_that_stays_does_not_keep_the_others(platform: Platform) -> None:
    first, second = (platform.submit(text=TEXT).get_json()["job_id"] for _ in range(2))
    for job_id in (first, second):
        platform.work(job_id)
    stuck = platform.reports / f"{first}.json"
    stuck.unlink()
    stuck.mkdir()  # Cannot be deleted like a file, on any system
    store = JobStore(platform.config.store.data_dir)
    done = delete_old(store, platform.reports, LATER)
    assert (done.reports, done.failed) == (1, 1)
    assert not (platform.reports / f"{second}.json").exists()
    assert store.events(first)[-1].kind != "deleted"  # Not said before it is true
    stuck.rmdir()
    assert delete_old(store, platform.reports, LATER).failed == 0
    assert store.events(first)[-1].kind == "deleted"
    store.close()


def settings(folder: Path, store: str) -> Path:
    file = folder / "config.toml"
    file.write_text(f'[queue]\npoll_ms = 10\n[store]\ndata_dir = "{(folder / "data").as_posix()}"\n{store}',
                    encoding="utf-8")
    return file


@pytest.mark.parametrize("on", [True, False])
def test_the_daemon_deletes_only_if_told_to(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, on: bool) -> None:
    config = load_config(settings(tmp_path, "report_retention_days = 1\ndelete_automatically = true\n" if on else ""))
    calls: list[int] = []

    def seen(_store: JobStore, _folder: Path, days: int) -> Any:
        calls.append(days)
        if len(calls) == 1:
            raise RuntimeError("broken once")  # The next try must come all the same
        return SimpleNamespace(failed=0)

    monkeypatch.setattr("factualexec.daemon.delete_old", seen)
    monkeypatch.setattr("factualexec.daemon.DELETE_EVERY_SECONDS", 0.01)
    monkeypatch.setattr("factualexec.daemon.worker_loop", lambda *a, running, **k: _until(lambda: not running()))
    daemon = Daemon(config)
    monkeypatch.setattr(daemon, "queue", SimpleNamespace(close=lambda: None))
    thread = threading.Thread(target=daemon.run)
    thread.start()
    if on:
        _until(lambda: len(calls) >= 2)
    else:
        time.sleep(0.1)
    daemon.stop()
    thread.join(timeout=10)
    assert set(calls) == ({1} if on else set())


def _until(true: Any) -> None:
    end = time.monotonic() + 10
    while not true():
        assert time.monotonic() < end
        time.sleep(0.01)


def test_no_automatic_deletion_at_once(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="at least 1"):
        load_config(settings(tmp_path, "report_retention_days = 0\ndelete_automatically = true\n"))


def test_the_api_says_when_reports_go(tmp_path: Path) -> None:
    from factualexec.web import create_app

    for store, days in (("", None), ("report_retention_days = 7\ndelete_automatically = true\n", 7)):
        app = create_app(str(settings(tmp_path, store)))
        health = app.test_client().get("/api/v1/health").get_json()
        fits("Health", health)
        assert health["deletes_after_days"] == days
        app._fr_close()
    assert SCHEMA_FILE.name == "api-1.2.json"


def test_the_command_deletes_one_job(platform: Platform, capsys: pytest.CaptureFixture[str]) -> None:
    job_id = platform.submit(text=TEXT, details="separate").get_json()["job_id"]
    platform.work(job_id)
    config = str(platform.reports.parents[1] / "config.toml")
    assert main(["--config", config, "delete", job_id]) == 0
    assert "removed 2 report file(s) and 1 narrative(s)" in capsys.readouterr().out
    assert on_disk(platform, "Hanson") == []
    assert main(["--config", config, "delete", "nope"]) == 1


def test_a_database_that_was_moved(tmp_path: Path) -> None:
    """The store knows the old place of the files. They are deleted there and at the new one."""
    store = JobStore(tmp_path / "data")
    old, new = tmp_path / "old", tmp_path / "new"
    for folder in (old, new):
        folder.mkdir()
        (folder / "job_1.input.txt").write_text("text", encoding="utf-8")
    job = store.create_job("job_1", "r", "x", {}, {"_payload_path": str(old / "job_1.input.txt")})
    assert delete_job(store, new, job) == (0, 2)
    queue: Any = SimpleNamespace(acknowledge=lambda _id: None)
    config = load_config(settings(tmp_path, ""))
    assert run_job(store, queue, QueuedJob("job_1", "1-0"), "w", config, new) == "cancelled"
    store.close()
