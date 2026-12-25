"""
The FactualReport Platform TUI — ``fr tui``.

A live dashboard over the job store and event log: the queue at a glance, the
running jobs, and the stage-by-stage progress of the job you select. It reads
the same SQLite event log ``fr watch`` reads, so it adds no new plumbing — it
is a rendering of what the daemon already records (SDD-001 §9, "TUI later").

Stdlib only: Python's curses is in the standard library on Linux, so the TUI
adds no dependency and the platform stays sovereignty-clean.

Keys:
    j / down      move selection down
    k / up        move selection up
    g             jump to the top
    G             jump to the bottom
    r             refresh now (the view also refreshes on its own)
    q             quit
"""

from __future__ import annotations

import curses
import time
from typing import Any

from factualexec.config import Config, load_config
from factualexec.store import Job, JobStore

REFRESH_SECONDS = 1.0

# How many stage events back the progress pane shows at most.
MAX_STAGE_LINES = 12


def run_tui(config_path: str | None = None) -> int:
    """Entry point for ``fr tui``. Blocks until the user quits."""
    config = load_config(config_path)
    store = JobStore(config.store.data_dir)
    try:
        curses.wrapper(_main, store, config)
    finally:
        store.close()
    return 0


def _main(stdscr: Any, store: JobStore, config: Config) -> None:
    curses.curs_set(0)
    stdscr.nodelay(True)
    stdscr.keypad(True)
    if curses.has_colors():
        curses.start_color()
        curses.use_default_colors()
        curses.init_pair(1, curses.COLOR_GREEN, -1)   # done / healthy
        curses.init_pair(2, curses.COLOR_RED, -1)     # failed / down
        curses.init_pair(3, curses.COLOR_YELLOW, -1)  # running / queued
        curses.init_pair(4, curses.COLOR_CYAN, -1)    # headings

    selected = 0
    last_refresh = 0.0
    jobs: list[Job] = []
    while True:
        now = time.monotonic()
        if now - last_refresh >= REFRESH_SECONDS:
            jobs = store.list_jobs(limit=200)
            selected = min(selected, max(0, len(jobs) - 1))
            last_refresh = now

        key = stdscr.getch()
        if key in (ord("q"), ord("Q")):
            return
        elif key in (ord("j"), curses.KEY_DOWN):
            selected = min(selected + 1, max(0, len(jobs) - 1))
        elif key in (ord("k"), curses.KEY_UP):
            selected = max(selected - 1, 0)
        elif key == ord("g"):
            selected = 0
        elif key == ord("G"):
            selected = max(0, len(jobs) - 1)
        elif key == ord("r"):
            last_refresh = 0.0  # force a refresh on the next loop

        _draw(stdscr, store, jobs, selected)
        time.sleep(0.05)


def _draw(stdscr: Any, store: JobStore, jobs: list[Job], selected: int) -> None:
    stdscr.erase()
    height, width = stdscr.getmaxyx()

    _draw_header(stdscr, store, 0, width)
    _draw_job_list(stdscr, jobs, selected, 2, width, height - 2)
    if jobs:
        _draw_detail(stdscr, store, jobs[selected], 2 + min(len(jobs), height - 4) + 1, width, height)
    stdscr.refresh()


def _draw_header(stdscr: Any, store: JobStore, row: int, width: int) -> None:
    queued = store.count_queued()
    text = f" FactualReport Platform   queued: {queued}   j/k move · r refresh · q quit "
    attr = curses.color_pair(4) | curses.A_BOLD if curses.has_colors() else curses.A_BOLD
    _addnstr(stdscr, row, 0, text[:width], attr)


def _draw_job_list(
    stdscr: Any, jobs: list[Job], selected: int, start: int, width: int, height: int
) -> None:
    head = " JOBS "
    _addnstr(stdscr, start, 0, head[:width], curses.A_UNDERLINE)
    rows = height - start - 4  # leave room for the detail pane
    for i, job in enumerate(jobs[:max(0, rows)]):
        row = start + 1 + i
        mark = ">" if i == selected else " "
        line = f"{mark} {job.job_id:<20} {job.status:<10} {job.created_at[11:19]}"
        attr = _status_attr(job.status)
        if i == selected:
            attr |= curses.A_REVERSE
        _addnstr(stdscr, row, 0, line[:width], attr)


def _status_attr(status: str) -> int:
    if not curses.has_colors():
        return curses.A_NORMAL
    if status == "done":
        return curses.color_pair(1)
    if status in ("failed", "cancelled"):
        return curses.color_pair(2)
    return curses.color_pair(3)


def _draw_detail(
    stdscr: Any, store: JobStore, job: Job, start: int, width: int, height: int
) -> None:
    if start >= height - 1:
        return
    _addnstr(stdscr, start, 0, f" {job.job_id} — {job.status} ".ljust(width)[:width], curses.A_UNDERLINE)
    row = start + 1
    budget = height - row - 1

    events = store.events(job.job_id)
    stages = [e for e in events if e.kind == "stage"]
    if stages:
        done = stages[-1].data.get("index", 0)
        total = stages[-1].data.get("total", 0)
        pct = int(done / total * 100) if total else 0
        bar_width = max(10, width - 20)
        filled = int(bar_width * pct / 100)
        bar = "█" * filled + "░" * (bar_width - filled)
        _addnstr(stdscr, row, 0, f" progress [{bar}] {pct}% ".ljust(width)[:width],
                 _status_attr(job.status))
        row += 1
        budget -= 1
        for event in stages[-MAX_STAGE_LINES:]:
            if row >= start + budget + MAX_STAGE_LINES:
                break
            data = event.data
            line = f"   stage {data.get('index')}/{data.get('total')}  {data.get('stage')}"
            _addnstr(stdscr, row, 0, line[:width], curses.A_NORMAL)
            row += 1
    elif job.terminal:
        _addnstr(stdscr, row, 0, f" {job.status} — no stage events recorded".ljust(width)[:width],
                 _status_attr(job.status))
    else:
        _addnstr(stdscr, row, 0, " waiting for the worker to pick it up".ljust(width)[:width],
                 curses.A_NORMAL)

    if job.error:
        row += 1
        if row < height:
            _addnstr(stdscr, row, 0, f" error: {job.error}".ljust(width)[:width],
                     curses.color_pair(2) if curses.has_colors() else curses.A_NORMAL)


def _addnstr(stdscr: Any, row: int, col: int, text: str, attr: int) -> None:
    """addnstr that never raises on a short or full screen."""
    height, width = stdscr.getmaxyx()
    if row < 0 or row >= height or col >= width:
        return
    try:
        stdscr.addnstr(row, col, text, width - col, attr)
    except curses.error:
        pass
