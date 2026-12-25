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
import uuid
from pathlib import Path
from typing import Any

from factualexec.config import Config, ConfigError, load_config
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
    p.add_argument("--mode", default="report", help="report | structured | raw")
    p.add_argument("--selection", default="strict")
    p.add_argument("--ai-review", default="off", help="off | auto | claude | openai | ollama")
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

    return parser


# -- commands -----------------------------------------------------------------------


def _cmd_serve(args: argparse.Namespace) -> int:
    from factualexec.daemon import Daemon

    config, _, _ = _open(args.config)
    daemon = Daemon(config)
    daemon.install_signal_handlers()
    print(f" serving on {config.queue.redis_url} with {config.queue.workers} worker(s)")
    daemon.run()
    print(" stopped")
    return 0


def _cmd_submit(args: argparse.Namespace) -> int:
    from factualexec.store import JobStore  # noqa: F401  (used via _open)

    config, store, queue = _open(args.config)
    text = _read_text(args)
    if text is None:
        print("submit: no narrative (give text, --file, or - on stdin)", file=sys.stderr)
        return 2

    job_id = f"job_{uuid.uuid4().hex[:12]}"
    request_id = f"req_{uuid.uuid4().hex[:12]}"
    from factualreport.record import fingerprint

    # Keep the narrative where the worker can read it, not in the store: the
    # store holds a fingerprint, never the text (SDD-001 §7 discipline).
    reports_dir = Path(config.store.data_dir).expanduser() / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)
    payload = reports_dir / f"{job_id}.input.txt"
    payload.write_text(text, encoding="utf-8")

    options = {
        "mode": args.mode,
        "selection": args.selection,
        "ai_review": args.ai_review,
    }
    store.create_job(
        job_id=job_id,
        request_id=request_id,
        text_fingerprint=fingerprint(text.encode("utf-8")),
        options=options,
        metadata={"_payload_path": str(payload)},
        submitted_by="cli",
    )
    # Enqueue is best-effort: the store is the source of truth, so a job is
    # recorded even when Redis is down. The daemon re-enqueues anything the
    # store says is waiting but the queue lost (SDD-001 §4).
    try:
        queue.submit(job_id)
    except Exception as e:
        print(f"note: queued in the store but not in Redis ({e}); "
              f"the daemon will pick it up", file=sys.stderr)
    print(job_id)

    if args.wait:
        return _wait_for(store, job_id)
    return 0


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
    last_seq = 0
    while True:
        job = store.get_job(args.job_id)
        if job is None:
            print(f"no job {args.job_id}", file=sys.stderr)
            return 1
        for event in store.events(args.job_id, after_seq=last_seq):
            last_seq = event.seq
            _print_event(event)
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
    _, store, _ = _open(args.config)
    for job in store.list_jobs(limit=args.limit):
        print(f"{job.job_id}  {job.status}  {job.created_at}")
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


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
