"""
FactualReport Platform CLI — ``fr``.

The platform's human surface (SDD-001 §9): submit jobs, watch them move, read
history, manage settings. Every command talks to the store and the queue the
daemon uses; ``fr serve`` runs the daemon itself.

Built on argparse, like the NTNRT CLI, so the two feel like one family.
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path
from typing import Any

from factualexec.config import Config, ConfigError, load_config
from factualexec.deletion import delete_job, delete_old
from factualexec.queue import RedisQueue
from factualexec.store import JobStore


def _use_utf8_output() -> None:
    for stream in (sys.stdout, sys.stderr):
        encoding = (getattr(stream, "encoding", None) or "utf-8").lower().replace("-", "")
        if encoding != "utf8" and hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")


def _open(config_path: str | None) -> tuple[Config, JobStore, RedisQueue]:
    """Load config and open the store and queue it describes."""
    config = load_config(config_path)
    store = JobStore(config.store.data_dir)
    queue = RedisQueue(config.queue.redis_url)
    return config, store, queue


def main(argv: list[str] | None = None) -> int:
    _use_utf8_output()
    parser = _build_parser()
    args = parser.parse_args(argv)
    if not hasattr(args, "handler"):
        parser.print_help()
        return 2
    try:
        result = args.handler(args)
        return int(result) if result is not None else 0
    except ConfigError as e:
        print(f"configuration: {e}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        return 130


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="fr", description="FactualReport Platform")
    parser.add_argument("--config", default=None, help="settings file (default ~/.config/fr/config.toml)")
    sub = parser.add_subparsers(dest="command")

    p = sub.add_parser("serve", help="run the daemon: queue workers + recorder")
    p.set_defaults(handler=_cmd_serve)

    p = sub.add_parser("submit", help="submit a narrative as a job")
    p.add_argument("text", nargs="?", help="the narrative, or - to read stdin")
    p.add_argument("--file", default=None, help="read the narrative from this file")
    p.add_argument("--batch", default=None,
                   help="a file of narratives to submit as many jobs")
    p.add_argument("--batch-format", default="auto", choices=("auto", "lines", "paragraphs"),
                   help="how the batch file is laid out (default: auto)")
    p.add_argument("--mode", default="report", help="report | structured | raw")
    p.add_argument("--selection", default="strict")
    p.add_argument("--ai-review", default=None, help="off | auto | claude | openai | ollama (default: the daemon's [llm] config)")
    p.add_argument("--wait", action="store_true", help="block until the job finishes")
    p.set_defaults(handler=_cmd_submit)

    p = sub.add_parser("status", help="one job, or the queue overview")
    p.add_argument("job_id", nargs="?", default=None)
    p.set_defaults(handler=_cmd_status)

    p = sub.add_parser("watch", help="follow a job's stages live")
    p.add_argument("job_id")
    p.set_defaults(handler=_cmd_watch)

    p = sub.add_parser("history", help="recent jobs, newest first")
    p.add_argument("-n", "--limit", type=int, default=20)
    p.set_defaults(handler=_cmd_history)

    p = sub.add_parser("cancel", help="cancel a job that has not finished")
    p.add_argument("job_id")
    p.set_defaults(handler=_cmd_cancel)

    p = sub.add_parser("models", help="probe the configured LLM providers")
    p.set_defaults(handler=_cmd_models)

    p = sub.add_parser("config", help="read or change settings")
    config_sub = p.add_subparsers(dest="config_command")
    g = config_sub.add_parser("get", help="print a setting, or all of them")
    g.add_argument("key", nargs="?", default=None, help="e.g. queue.workers")
    g.set_defaults(handler=_cmd_config_get)
    s = config_sub.add_parser("set", help="change a setting")
    s.add_argument("key")
    s.add_argument("value")
    s.set_defaults(handler=_cmd_config_set)

    p = sub.add_parser("delete", help="delete the report, the names and the narrative of one job, now")
    p.add_argument("job_id")
    p.set_defaults(handler=_cmd_delete)

    p = sub.add_parser("gc", help="delete old reports and the narratives of jobs that ended; events never expire")
    p.add_argument("--days", type=int, default=None, help="override retention")
    p.set_defaults(handler=_cmd_gc)

    p = sub.add_parser("tui", help="live dashboard over the job log")
    p.set_defaults(handler=_cmd_tui)

    p = sub.add_parser("web", help="read-only web dashboard over the job log")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8000)
    p.set_defaults(handler=_cmd_web)

    p = sub.add_parser("telemetry", help="export the event log to an OTLP endpoint once")
    p.set_defaults(handler=_cmd_telemetry)

    return parser


# -- commands -----------------------------------------------------------------------


def _cmd_serve(args: argparse.Namespace) -> int:
    from factualexec.daemon import Daemon

    config, _, _ = _open(args.config)
    daemon = Daemon(config)
    daemon.install_signal_handlers()
    print(f" serving on {config.queue.redis_url} with {config.queue.workers} worker(s), as {daemon.pool}", flush=True)
    daemon.run()
    print(" stopped")
    return 0


def _cmd_submit(args: argparse.Namespace) -> int:
    config, store, queue = _open(args.config)
    options = {
        "mode": args.mode,
        "selection": args.selection,
    }
    # Only an explicit --ai-review goes into the request; without it the worker
    # applies the daemon's [llm] config as the default (SDD-001 decision 4).
    if args.ai_review is not None:
        options["ai_review"] = args.ai_review

    if args.batch:
        return _cmd_submit_batch(args, config, store, queue, options)

    text = _read_text(args)
    if text is None:
        print("submit: no narrative (give text, --file, --batch, or - on stdin)", file=sys.stderr)
        return 2
    job_id = _submit_one(store, queue, config, text, options, submitted_by="cli")
    print(job_id)
    if args.wait:
        return _wait_for(store, job_id)
    return 0


def _submit_one(
    store: Any, queue: Any, config: Any, text: str, options: dict[str, Any], *, submitted_by: str
) -> str:
    """Record one narrative as a job and enqueue it. Returns the job id.

    Delegates to factualexec.submit so the CLI and the web surface share one
    implementation: payload file + fingerprint (SDD-001 §7), best-effort enqueue
    (SDD-001 §4).
    """
    from factualexec.submit import submit

    return submit(
        store, queue, config, text, options,
        submitted_by=submitted_by,
        on_enqueue_error=lambda e: print(
            f"note: queued in the store but not in Redis ({e}); "
            f"the daemon will pick it up", file=sys.stderr,
        ),
    )


def _cmd_submit_batch(
    args: argparse.Namespace, config: Any, store: Any, queue: Any, options: dict[str, Any]
) -> int:
    """Submit every narrative in a file as its own job. No UI, no waiting.

    Two layouts are read: one narrative per line, or narratives separated by
    blank lines (a paragraph per job). This is the CFPB-archive-scale path —
    headless by design (SDD-001 §8).
    """
    path = Path(args.batch)
    if not path.exists():
        print(f"submit: batch file not found: {path}", file=sys.stderr)
        return 2
    narratives = _read_batch(path, getattr(args, "batch_format", "auto"))
    if not narratives:
        print(f"submit: batch file held no narratives: {path}", file=sys.stderr)
        return 2
    ids: list[str] = []
    for text in narratives:
        ids.append(_submit_one(store, queue, config, text, options, submitted_by="batch"))
    print(f"submitted {len(ids)} job(s) from {path}")
    for job_id in ids:
        print(job_id)
    return 0


def _read_batch(path: Path, fmt: str = "auto") -> list[str]:
    """Read a batch file into narratives.

    ``lines``: one narrative per line. ``paragraphs``: blank-line-separated
    blocks. ``auto``: paragraphs when the file has a blank line, else lines.
    """
    raw = path.read_text(encoding="utf-8")
    if fmt == "lines":
        return [line.strip() for line in raw.splitlines() if line.strip()]
    if fmt == "paragraphs":
        return [block.strip() for block in raw.split("\n\n") if block.strip()]
    if "\n\n" in raw:
        return [block.strip() for block in raw.split("\n\n") if block.strip()]
    return [line.strip() for line in raw.splitlines() if line.strip()]


def _read_text(args: argparse.Namespace) -> str | None:
    if args.file:
        return Path(args.file).read_text(encoding="utf-8")
    if args.text == "-":
        return sys.stdin.read()
    if args.text:
        return str(args.text)
    return None


def _wait_for(store: JobStore, job_id: str, timeout: float = 300.0) -> int:
    """Block until the job reaches a terminal status; print the outcome."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        job = store.get_job(job_id)
        if job is None:
            print("job vanished", file=sys.stderr)
            return 1
        if job.terminal:
            print(f"{job.status}")
            if job.error:
                print(job.error, file=sys.stderr)
            return 0 if job.status == "done" else 1
        time.sleep(0.2)
    print("timed out waiting", file=sys.stderr)
    return 1


def _cmd_status(args: argparse.Namespace) -> int:
    config, store, queue = _open(args.config)
    if args.job_id:
        job = store.get_job(args.job_id)
        if job is None:
            print(f"no job {args.job_id}", file=sys.stderr)
            return 1
        print(f"{job.job_id}  {job.status}")
        # The progress model (SDD-001 §6.1): position, ETA, stage timing.
        from factualexec.progress import format_progress, progress

        p = progress(store, job, store.events(job.job_id), config.queue.workers)
        line = format_progress(p)
        if line != "no progress yet":
            print(f"  {line}")
        if job.error:
            print(f"  error: {job.error}")
        if job.report_path:
            print(f"  report: {job.report_path}")
        return 0
    # Overview
    health = "up" if queue.healthy() else "DOWN"
    print(f"redis: {health}  queued: {store.count_queued()}")
    for job in store.list_jobs(limit=10):
        print(f"  {job.job_id}  {job.status}")
    return 0


def _cmd_watch(args: argparse.Namespace) -> int:
    config, store, _ = _open(args.config)
    from factualexec.progress import format_progress, progress

    last_seq = 0
    last_line = ""
    while True:
        job = store.get_job(args.job_id)
        if job is None:
            print(f"no job {args.job_id}", file=sys.stderr)
            return 1
        for event in store.events(args.job_id, after_seq=last_seq):
            last_seq = event.seq
            _print_event(event)
        # The progress model line, redrawn in place as the job moves.
        line = format_progress(progress(store, job, store.events(args.job_id), config.queue.workers))
        if line != last_line:
            print(f"  {line}")
            last_line = line
        if job.terminal:
            return 0 if job.status == "done" else 1
        time.sleep(0.3)


def _print_event(event: Any) -> None:
    data = event.data
    if event.kind == "stage":
        bar = f"stage {data.get('index')}/{data.get('total')}"
        print(f"  NTNRT {bar:>12}  {data.get('stage')}")
    elif event.kind == "llm":
        print(f"  LLM   {data.get('step')}: {data.get('outcome')}")
    elif event.kind == "status":
        print(f"  -> {data.get('status')}")
    elif event.kind == "error":
        print(f"  !! {data.get('error')}")
    elif event.kind == "completed":
        print(f"  done in {data.get('total_ms')}ms")


def _cmd_history(args: argparse.Namespace) -> int:
    config, store, _ = _open(args.config)
    for job in store.list_jobs(limit=args.limit):
        line = f"{job.job_id}  {job.status}  {job.created_at}"
        if job.error:
            line += f"  ({job.error.splitlines()[0][:60]})"
        print(line)
    return 0


def _cmd_cancel(args: argparse.Namespace) -> int:
    _, store, _ = _open(args.config)
    try:
        job = store.cancel(args.job_id)
    except Exception as e:
        print(f"cancel: {e}", file=sys.stderr)
        return 1
    print(f"{job.job_id} -> {job.status}")
    return 0


def _cmd_models(args: argparse.Namespace) -> int:
    from factualexec.models import probe

    config, _, _ = _open(args.config)
    print(f"configured provider: {config.llm.provider}")
    if config.llm.model:
        print(f"configured model:     {config.llm.model}")
    for status in probe(config.llm):
        mark = "+" if status.configured else "-"
        reach = "" if not status.configured else (" reachable" if status.reachable else " not reachable")
        print(f"  [{mark}] {status.name:<10}{reach}  {status.detail}")
    return 0


def _cmd_config_get(args: argparse.Namespace) -> int:
    import tomllib

    config, _, _ = _open(args.config)
    path = args.config or _default_config_path()
    data: dict[str, Any] = {}
    if path and Path(path).exists():
        data = tomllib.loads(Path(path).read_text(encoding="utf-8"))
    if args.key:
        section, _, key = args.key.partition(".")
        value = data.get(section, {}).get(key)
        if value is None:
            print(f"{args.key} is not set (using the default)")
        else:
            print(f"{args.key} = {value}")
        return 0
    # Print the effective config as TOML-ish lines.
    print(f"queue.workers = {config.queue.workers}")
    print(f"queue.pool = {config.queue.pool}")
    print(f"queue.redis_url = {config.queue.redis_url}")
    print(f"queue.poll_ms = {config.queue.poll_ms}")
    print(f"llm.provider = {config.llm.provider}")
    if config.llm.model:
        print(f"llm.model = {config.llm.model}")
    if config.llm.temperature is not None:
        print(f"llm.temperature = {config.llm.temperature}")
    print(f"store.data_dir = {config.store.data_dir}")
    print(f"store.report_retention_days = {config.store.report_retention_days}")
    print(f"store.delete_automatically = {str(config.store.delete_automatically).lower()}")
    return 0


def _cmd_config_set(args: argparse.Namespace) -> int:
    """Change a setting in the config file, creating it if needed.

    Only keys the platform knows are accepted — the same rule as load_config —
    so a typo is caught here, not silently ignored until the daemon reads it.
    """
    from factualexec.config import _SECTIONS

    path = Path(args.config) if args.config else _default_config_path()
    if path is None:
        print("config set: no config file to write (pass --config)", file=sys.stderr)
        return 2
    section, _, key = args.key.partition(".")
    if section not in _SECTIONS or key not in _SECTIONS[section]:
        print(f"config set: unknown setting {args.key}", file=sys.stderr)
        return 2
    # Coerce to the section's declared type.
    expected = _SECTIONS[section][key]
    value = _coerce(args.value, expected, args.key)
    if value is _BAD:
        return 2
    data: dict[str, Any] = {}
    if path.exists():
        import tomllib

        data = tomllib.loads(path.read_text(encoding="utf-8"))
    data.setdefault(section, {})[key] = value
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(_dump_toml(data), encoding="utf-8")
    print(f"{args.key} = {value}")
    return 0


def _default_config_path() -> Path | None:
    from factualexec.config import DEFAULT_CONFIG_PATH

    return DEFAULT_CONFIG_PATH if DEFAULT_CONFIG_PATH.exists() else None


def _coerce(value: str, expected: tuple[type, ...], key: str) -> Any:
    """Parse a CLI value into the type the setting expects."""
    if bool in expected:
        if value.lower() in ("true", "false"):
            return value.lower() == "true"
        print(f"config set: {key} needs true or false, got {value!r}", file=sys.stderr)
        return _BAD
    if int in expected and float not in expected:
        try:
            return int(value)
        except ValueError:
            print(f"config set: {key} needs a whole number, got {value!r}", file=sys.stderr)
            return _BAD
    if float in expected:
        try:
            return float(value)
        except ValueError:
            print(f"config set: {key} needs a number, got {value!r}", file=sys.stderr)
            return _BAD
    return value


_BAD = object()


def _dump_toml(data: dict[str, Any]) -> str:
    """Minimal TOML writer for the flat sections the platform uses."""
    lines: list[str] = []
    for section, values in data.items():
        lines.append(f"[{section}]")
        for key, value in values.items():
            lines.append(f"{_toml_key(key)} = {_toml_value(value)}")
        lines.append("")
    return "\n".join(lines)


def _toml_key(key: str) -> str:
    return key if key.isidentifier() else f'"{key}"'


def _toml_value(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return str(value)
    escaped = str(value).replace('\\', "\\\\").replace('"', '\\"')
    return f'"{escaped}"'


def _cmd_gc(args: argparse.Namespace) -> int:
    """
    Delete the reports, lists of names and narratives of jobs that ended long ago.

    A narrative that still waits or runs stays, however old it is: the worker
    needs it. The event log stays, without the words of an error.
    """
    config, store, _ = _open(args.config)
    days = args.days if args.days is not None else config.store.report_retention_days
    reports_dir = config.data_path / "reports"
    if not reports_dir.exists():
        print("nothing to collect")
        return 0
    done = delete_old(store, reports_dir, days)
    print(f"removed {done.reports} report file(s) and {done.narratives} narrative(s) older than {days} day(s)")
    if done.unknown:
        print(f"kept {done.unknown} narrative(s) that belong to no job, in {reports_dir}")
    if done.failed:
        print(f"could not delete the files of {done.failed} job(s), in {reports_dir}", file=sys.stderr)
        return 1
    return 0


def _cmd_delete(args: argparse.Namespace) -> int:
    """Delete what one job holds, now."""
    config, store, _ = _open(args.config)
    job = store.get_job(args.job_id)
    if job is None:
        print(f"no such job: {args.job_id}", file=sys.stderr)
        return 1
    reports, narratives = delete_job(store, config.data_path / "reports", job)
    print(f"{job.job_id}: removed {reports} report file(s) and {narratives} narrative(s)")
    return 0


def _cmd_tui(args: argparse.Namespace) -> int:
    try:
        from factualexec.tui import run_tui
    except ModuleNotFoundError as e:
        if e.name not in ("curses", "_curses"):
            raise
        # Python on Windows comes without curses
        print("tui: not available here, this Python has no curses. Use `fr status`, "
              "`fr watch` or `fr web`.", file=sys.stderr)
        return 2
    return run_tui(args.config)


def _cmd_web(args: argparse.Namespace) -> int:
    from factualexec.web import run_web

    return run_web(args.config, host=args.host, port=args.port)


def _cmd_telemetry(args: argparse.Namespace) -> int:
    from factualexec.telemetry import export_once

    config, store, _ = _open(args.config)
    result = export_once(store, config)
    if result.pushed:
        print(f"exported {result.spans} span(s) and {result.metrics} metric point(s)")
        return 0
    print(f"telemetry: export failed — {result.error}", file=sys.stderr)
    return 1


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
