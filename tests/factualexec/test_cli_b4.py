"""Tests for the B4 CLI commands: models, config get/set, gc."""

from __future__ import annotations

from pathlib import Path

import pytest

from factualexec.cli import main
from factualexec.config import load_config


@pytest.fixture()
def env(tmp_path: Path) -> Path:
    data = tmp_path / "data"
    config = tmp_path / "config.toml"
    config.write_text(
        f"[queue]\nworkers = 1\n[store]\ndata_dir = \"{data.as_posix()}\"\n",
        encoding="utf-8",
    )
    return config


def test_models_lists_providers(env: Path, capsys, monkeypatch) -> None:
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    code = main(["--config", str(env), "models"])
    out = capsys.readouterr().out
    assert code == 0
    assert "anthropic" in out
    assert "openai" in out
    assert "ANTHROPIC_API_KEY not set" in out


def test_config_get_all(env: Path, capsys) -> None:
    code = main(["--config", str(env), "config", "get"])
    out = capsys.readouterr().out
    assert code == 0
    assert "queue.workers" in out
    assert "store.data_dir" in out


def test_config_get_one(env: Path, capsys) -> None:
    code = main(["--config", str(env), "config", "get", "queue.workers"])
    out = capsys.readouterr().out
    assert code == 0
    assert "queue.workers = 1" in out


def test_config_set_and_get(env: Path, capsys) -> None:
    code = main(["--config", str(env), "config", "set", "queue.workers", "4"])
    assert code == 0
    assert "queue.workers = 4" in capsys.readouterr().out
    # The value persisted and reads back.
    code = main(["--config", str(env), "config", "get", "queue.workers"])
    assert "queue.workers = 4" in capsys.readouterr().out


def test_config_set_unknown_refused(env: Path, capsys) -> None:
    code = main(["--config", str(env), "config", "set", "queue.nope", "1"])
    assert code == 2
    assert "unknown setting" in capsys.readouterr().err


def test_config_set_bad_number_refused(env: Path, capsys) -> None:
    code = main(["--config", str(env), "config", "set", "queue.workers", "many"])
    assert code == 2
    assert "whole number" in capsys.readouterr().err


def test_gc_empty(env: Path, capsys) -> None:
    code = main(["--config", str(env), "gc"])
    out = capsys.readouterr().out
    assert code == 0
    assert "nothing to collect" in out


def test_gc_removes_old_reports(env: Path, capsys) -> None:
    import os
    import time

    data = Path(env.read_text().split('data_dir = "')[1].rstrip('"\n'))
    reports = data / "reports"
    reports.mkdir(parents=True, exist_ok=True)
    old = reports / "job_old.json"
    old.write_text("{}", encoding="utf-8")
    ancient = time.time() - 40 * 86400
    os.utime(old, (ancient, ancient))
    fresh = reports / "job_new.json"
    fresh.write_text("{}", encoding="utf-8")

    code = main(["--config", str(env), "gc", "--days", "30"])
    out = capsys.readouterr().out
    assert code == 0
    assert "removed 1" in out
    assert not old.exists()
    assert fresh.exists()  # the fresh report stays


def test_gc_deletes_the_narratives_of_ended_jobs_only(env: Path, capsys) -> None:
    """A narrative goes with its report. One that still waits or runs stays, however old."""
    import sqlite3

    from factualexec.store import JobStore

    data = load_config(env).data_path
    store = JobStore(data)
    ids = {}
    for status in ("done", "refused", "failed", "cancelled", "running", "queued", "fresh"):
        main(["--config", str(env), "submit", f"I walked home. ({status})"])
        ids[status] = capsys.readouterr().out.split()[-1]
        if status != "queued":
            store.set_status(ids[status], "done" if status == "fresh" else status)
    with sqlite3.connect(data / "jobs.sqlite") as conn:
        old = "2020-01-01T00:00:00.000+00:00"
        conn.execute("UPDATE jobs SET created_at = ?, updated_at = ?", (old, old))
        conn.execute("UPDATE jobs SET finished_at = ? WHERE finished_at IS NOT NULL AND job_id != ?",
                     (old, ids["fresh"]))
    conn.close()
    events = store.events(ids["done"])

    assert main(["--config", str(env), "gc"]) == 0
    assert "and 4 narrative(s)" in capsys.readouterr().out
    left = {status for status, job in ids.items() if (data / "reports" / f"{job}.input.txt").exists()}
    assert left == {"running", "queued", "fresh"}
    assert store.events(ids["done"])[:-1] == events  # The log stays, and says that the rest is gone
    assert store.events(ids["done"])[-1].kind == "deleted"
    store.close()


def test_gc_keeps_a_narrative_without_a_job_and_says_so(env: Path, capsys) -> None:
    """gc does not guess about a file the store knows nothing of."""
    import os
    import time

    data = Path(env.read_text().split('data_dir = "')[1].rstrip('"\n'))
    reports = data / "reports"
    reports.mkdir(parents=True, exist_ok=True)
    payload = reports / "job_x.input.txt"
    payload.write_text("a narrative", encoding="utf-8")
    ancient = time.time() - 40 * 86400
    os.utime(payload, (ancient, ancient))

    main(["--config", str(env), "gc", "--days", "30"])
    assert payload.exists()
    assert "kept 1 narrative(s) that belong to no job" in capsys.readouterr().out


def test_config_set_turns_the_access_gate_on(env: Path, capsys) -> None:
    """The file must stay readable: `true` is not the text "true"."""
    assert main(["--config", str(env), "config", "set", "auth.token", "s3cret"]) == 0
    assert main(["--config", str(env), "config", "set", "auth.enabled", "true"]) == 0
    assert load_config(env).auth.enabled is True
    assert main(["--config", str(env), "config", "set", "auth.enabled", "maybe"]) == 2
    assert load_config(env).auth.enabled is True
