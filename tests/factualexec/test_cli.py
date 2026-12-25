"""Tests for the platform CLI (SDD-001 B3).

Each command runs against a temp data dir and a config file pointing at it, so
no Redis and no daemon are needed for submit/status/history/cancel — those
touch the store (SQLite) directly. ``fr serve`` is not exercised here (it
blocks); the daemon is tested in test_daemon.py.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from factualexec.cli import main


@pytest.fixture()
def env(tmp_path: Path, monkeypatch) -> Path:
    """A config file in a temp dir; returns its path."""
    data = tmp_path / "data"
    config = tmp_path / "config.toml"
    config.write_text(
        f"[queue]\nworkers = 1\nredis_url = \"redis://127.0.0.1:1/0\"\n"
        f"[store]\ndata_dir = \"{data.as_posix()}\"\n",
        encoding="utf-8",
    )
    return config


def test_submit_prints_job_id(env: Path, capsys) -> None:
    code = main(["--config", str(env), "submit", "The clerk lost my file on Monday."])
    out = capsys.readouterr().out.strip()
    assert code == 0
    assert out.startswith("job_")


def test_submit_from_file(env: Path, tmp_path: Path, capsys) -> None:
    narrative = tmp_path / "n.txt"
    narrative.write_text("On Tuesday the office misfiled a report.", encoding="utf-8")
    code = main(["--config", str(env), "submit", "--file", str(narrative)])
    assert code == 0
    assert capsys.readouterr().out.startswith("job_")


def test_submit_no_text_is_error(env: Path, capsys) -> None:
    code = main(["--config", str(env), "submit"])
    assert code == 2
    assert "no narrative" in capsys.readouterr().err


def test_status_shows_job(env: Path, capsys) -> None:
    main(["--config", str(env), "submit", "hello world"])
    job_id = capsys.readouterr().out.strip()
    code = main(["--config", str(env), "status", job_id])
    out = capsys.readouterr().out
    assert code == 0
    assert job_id in out
    assert "queued" in out


def test_status_unknown_job(env: Path, capsys) -> None:
    code = main(["--config", str(env), "status", "job_nope"])
    assert code == 1
    assert "no job" in capsys.readouterr().err


def test_status_overview(env: Path, capsys) -> None:
    main(["--config", str(env), "submit", "hello"])
    code = main(["--config", str(env), "status"])
    out = capsys.readouterr().out
    assert code == 0
    assert "redis:" in out
    assert "queued:" in out


def test_history_lists_jobs(env: Path, capsys) -> None:
    main(["--config", str(env), "submit", "first"])
    main(["--config", str(env), "submit", "second"])
    capsys.readouterr()  # clear the submit notes
    code = main(["--config", str(env), "history", "-n", "5"])
    out = capsys.readouterr().out
    assert code == 0
    lines = [line for line in out.splitlines() if line.strip().startswith("job_")]
    assert len(lines) == 2


def test_cancel(env: Path, capsys) -> None:
    main(["--config", str(env), "submit", "hello"])
    job_id = capsys.readouterr().out.strip()
    code = main(["--config", str(env), "cancel", job_id])
    out = capsys.readouterr().out
    assert code == 0
    assert "cancelled" in out


def test_watch_terminal_job(env: Path, capsys) -> None:
    """watch on an already-terminal job prints its events and returns."""
    main(["--config", str(env), "submit", "hello"])
    job_id = capsys.readouterr().out.strip()
    # Mark it done through the store so watch has something terminal to show.
    from factualexec.store import JobStore

    store = JobStore(_data_dir(env))
    store.set_status(job_id, "done")
    store.close()
    code = main(["--config", str(env), "watch", job_id])
    assert code == 0


def _data_dir(config_path: Path) -> Path:
    import tomllib

    data = tomllib.loads(config_path.read_text())
    return Path(data["store"]["data_dir"])
