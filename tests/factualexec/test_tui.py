"""Tests for the platform TUI (SDD-001 B7).

The TUI is a curses renderer over the job store; driving a real curses screen in
a test is fragile, so these tests exercise the pieces that matter — the store
reads it makes and the draw logic against a fake screen — plus the CLI wiring.
The interactive loop itself is verified by hand (fr tui in a terminal).
"""

from __future__ import annotations

import sys
from pathlib import Path
from types import ModuleType

import pytest

from factualexec.store import JobStore


@pytest.fixture()
def curses_here(monkeypatch) -> None:
    """Windows has no curses. Drawing on a fake screen only needs these names."""
    try:
        import curses  # noqa: F401
    except ModuleNotFoundError:
        fake = ModuleType("curses")
        fake.A_NORMAL, fake.A_BOLD, fake.A_UNDERLINE, fake.A_REVERSE = 0, 1, 2, 4
        fake.error = type("error", (Exception,), {})
        fake.has_colors = lambda: False
        fake.color_pair = lambda n: 0
        monkeypatch.setitem(sys.modules, "curses", fake)
        monkeypatch.delitem(sys.modules, "factualexec.tui", raising=False)


@pytest.fixture()
def store(tmp_path: Path) -> JobStore:
    s = JobStore(tmp_path)
    yield s
    s.close()


def _add(store: JobStore, job_id: str, status: str = "done") -> None:
    store.create_job(
        job_id=job_id, request_id=f"req_{job_id}", text_fingerprint="sha256:x",
        options={"mode": "report"}, metadata={},
    )
    if status != "queued":
        store.set_status(job_id, status, started=(status != "queued"))


def test_tui_is_a_cli_command(capsys) -> None:
    """`fr tui` exists and is wired to the TUI runner."""
    # We do not run the interactive loop here (it needs a TTY); we only confirm
    # the subcommand is registered and its handler resolves.
    import factualexec.cli as cli

    parser = cli._build_parser()
    args = parser.parse_args(["tui"])
    assert hasattr(args, "handler")
    assert args.handler is cli._cmd_tui


def test_tui_reads_jobs_and_stages(store: JobStore) -> None:
    """The data the TUI renders comes from the store: jobs + stage events."""
    _add(store, "job_a")
    _add(store, "job_b", "running")
    store.append_event("job_a", "stage", {"phase": "ntnrt", "stage": "segment",
                                          "index": 2, "total": 31, "elapsed_ms": 5})
    jobs = store.list_jobs(limit=200)
    assert {j.job_id for j in jobs} == {"job_a", "job_b"}
    stages = [e for e in store.events("job_a") if e.kind == "stage"]
    assert len(stages) == 1
    assert stages[0].data["total"] == 31


def test_without_curses_tui_says_so(monkeypatch, capsys) -> None:
    """Python on Windows has no curses: a sentence, not a traceback."""
    import factualexec.cli as cli

    monkeypatch.setitem(sys.modules, "curses", None)
    monkeypatch.delitem(sys.modules, "factualexec.tui", raising=False)
    assert cli.main(["tui"]) == 2
    assert "fr watch" in capsys.readouterr().err


def test_draw_does_not_raise_on_empty_store(tmp_path: Path, curses_here) -> None:
    """_draw must survive an empty store and a small screen without raising."""
    import curses

    from factualexec import tui

    class FakeStdscr:
        def __init__(self) -> None:
            self._height, self._width = 10, 40

        def getmaxyx(self):
            return (self._height, self._width)

        def erase(self):
            pass

        def refresh(self):
            pass

        def addnstr(self, row, col, text, maxlen, attr=0):
            # Accept anything; we only care that _draw does not raise.
            pass

    # curses.has_colors / color_pair are module-level; stub them so _draw's
    # color branches run without a real curses initialisation.
    real_has_colors = curses.has_colors
    real_color_pair = curses.color_pair
    curses.has_colors = lambda: False
    curses.color_pair = lambda n: 0
    try:
        store = JobStore(tmp_path)
        try:
            tui._draw(FakeStdscr(), store, [], 0)  # empty
            store.create_job(job_id="j", request_id="r", text_fingerprint="x",
                             options={}, metadata={})
            tui._draw(FakeStdscr(), store, store.list_jobs(limit=10), 0)  # one job
        finally:
            store.close()
    finally:
        curses.has_colors = real_has_colors
        curses.color_pair = real_color_pair


def test_status_attr_covers_all_statuses(curses_here) -> None:
    import curses

    from factualexec import tui

    real = curses.has_colors
    curses.has_colors = lambda: False
    try:
        # Without colors, every status maps to A_NORMAL and never raises.
        for status in ("queued", "running", "done", "refused", "failed", "cancelled"):
            tui._status_attr(status)
    finally:
        curses.has_colors = real
