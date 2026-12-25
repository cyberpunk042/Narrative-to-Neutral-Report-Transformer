"""Tests for batch submission (SDD-001 B6)."""

from __future__ import annotations

from pathlib import Path

import pytest

from factualexec.cli import _read_batch, main


@pytest.fixture()
def env(tmp_path: Path) -> Path:
    data = tmp_path / "data"
    config = tmp_path / "config.toml"
    config.write_text(
        f"[queue]\nworkers = 1\n[store]\ndata_dir = \"{data.as_posix()}\"\n",
        encoding="utf-8",
    )
    return config


def test_read_batch_one_per_line(tmp_path: Path) -> None:
    f = tmp_path / "b.txt"
    f.write_text("first narrative\nsecond narrative\n\n", encoding="utf-8")
    # auto sees the trailing blank line as a paragraph break; lines forces one-per-line.
    assert _read_batch(f, "lines") == ["first narrative", "second narrative"]
    assert _read_batch(f, "auto") == ["first narrative\nsecond narrative"]


def test_read_batch_paragraphs(tmp_path: Path) -> None:
    f = tmp_path / "b.txt"
    f.write_text("para one\nstill one\n\npara two\n", encoding="utf-8")
    assert _read_batch(f) == ["para one\nstill one", "para two"]


def test_batch_submits_each_as_a_job(env: Path, tmp_path: Path, capsys) -> None:
    batch = tmp_path / "batch.txt"
    batch.write_text("narrative one\nnarrative two\nnarrative three\n", encoding="utf-8")
    code = main(["--config", str(env), "submit", "--batch", str(batch), "--batch-format", "lines"])
    out = capsys.readouterr().out
    assert code == 0
    assert "submitted 3 job(s)" in out
    assert out.count("job_") == 3


def test_batch_paragraph_layout(env: Path, tmp_path: Path, capsys) -> None:
    batch = tmp_path / "batch.txt"
    batch.write_text("first para\nsecond line\n\nsecond para\n", encoding="utf-8")
    code = main(["--config", str(env), "submit", "--batch", str(batch)])
    out = capsys.readouterr().out
    assert code == 0
    assert "submitted 2 job(s)" in out


def test_batch_missing_file(env: Path, capsys) -> None:
    code = main(["--config", str(env), "submit", "--batch", "/no/such/file.txt"])
    assert code == 2
    assert "not found" in capsys.readouterr().err


def test_batch_empty_file(env: Path, tmp_path: Path, capsys) -> None:
    batch = tmp_path / "empty.txt"
    batch.write_text("\n\n  \n", encoding="utf-8")
    code = main(["--config", str(env), "submit", "--batch", str(batch)])
    assert code == 2
    assert "no narratives" in capsys.readouterr().err


def test_batch_jobs_are_in_history(env: Path, tmp_path: Path, capsys) -> None:
    batch = tmp_path / "batch.txt"
    batch.write_text("a\nb\nc\n", encoding="utf-8")
    main(["--config", str(env), "submit", "--batch", str(batch), "--batch-format", "lines"])
    capsys.readouterr()
    code = main(["--config", str(env), "history", "-n", "10"])
    out = capsys.readouterr().out
    assert code == 0
    lines = [line for line in out.splitlines() if line.strip().startswith("job_")]
    assert len(lines) == 3
