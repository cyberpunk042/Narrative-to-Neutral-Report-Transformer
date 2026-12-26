"""How many reports a minute does the daemon make, and with which workers?

    REDIS_URL=redis://127.0.0.1:6379/9 python scripts/bench_workers.py
    REDIS_URL=redis://127.0.0.1:6379/9 python scripts/bench_workers.py processes:7 processes:8

It starts a daemon of its own for each line, sends the same invented narratives through the
queue, and checks that each report says exactly what the Engine says about that text alone.
**It empties the queue in that Redis database:** take one that nothing else uses. Linux only.
"""

from __future__ import annotations

import json
import os
import platform
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).parent.parent))

import yaml

from factualexec.config import load_config
from factualexec.queue import RedisQueue
from factualexec.store import JobStore
from factualexec.submit import submit

ROOT = Path(__file__).parent.parent
SECONDS = 12.0  # About as long is measured for each line
OF_THE_RUN = ("request_id", "processing_time_ms", "record")  # Differs from report to report


def texts() -> list[str]:
    """Our test narratives of ordinary length: 100 to 400 words."""
    found = yaml.safe_load((ROOT / "data/narratives/narratives.yaml").read_text(encoding="utf-8"))
    found += json.loads((ROOT / "data/eval/step4/blind_narratives.json").read_text(encoding="utf-8"))
    return [each["text"] for each in found if 100 <= len(each["text"].split()) <= 400]


def said(report: Any) -> Any:
    """What a report says, without what belongs to its run."""
    if isinstance(report, dict):
        return {key: said(value) for key, value in report.items() if key not in OF_THE_RUN}
    return [said(each) for each in report] if isinstance(report, list) else report


def alone(narratives: list[str]) -> list[Any]:
    from factualreport import Engine

    engine = Engine()
    return [said(json.loads(engine.run(text).to_json())) for text in narratives]


def memory(pid: int) -> int:
    """MB of a process and all below it. What they share is counted once."""
    parents = {}
    for folder in Path("/proc").glob("[0-9]*"):
        try:
            parents[int(folder.name)] = int((folder / "stat").read_text().rsplit(")", 1)[1].split()[1])
        except OSError:
            continue
    family = {pid}
    while more := {child for child, parent in parents.items() if parent in family} - family:
        family |= more
    kilobytes = 0
    for member in family:
        lines = Path(f"/proc/{member}/smaps_rollup").read_text().splitlines()
        kilobytes += next(int(line.split()[1]) for line in lines if line.startswith("Pss:"))
    return kilobytes // 1024


def measure(redis: str, pool: str, workers: int, narratives: list[str], expected: list[Any]) -> tuple[float, int, int]:
    """Reports a minute, MB, and how many reports differ from the ones made alone."""
    with tempfile.TemporaryDirectory() as folder:
        settings = Path(folder) / "config.toml"
        settings.write_text(
            f'[queue]\nredis_url = "{redis}"\nworkers = {workers}\npool = "{pool}"\npoll_ms = 100\n'
            f'[store]\ndata_dir = "{folder}/data"\n', encoding="utf-8")
        config = load_config(settings)
        store, queue = JobStore(config.store.data_dir), RedisQueue(redis)
        queue.client.delete("fr:queue:jobs")
        daemon = subprocess.Popen(
            [sys.executable, "-c", "from factualexec.cli import main; raise SystemExit(main())",
             "--config", str(settings), "serve"], stdout=subprocess.DEVNULL)

        def send(which: list[int]) -> tuple[dict[str, int], float]:
            start = time.monotonic()
            jobs = {submit(store, queue, config, narratives[i], {"mode": "report"}, submitted_by="bench"): i
                    for i in which}
            while store.count_queued() or store.list_jobs(limit=1, status="running"):
                if daemon.poll() is not None:
                    raise SystemExit("The daemon ended")
                time.sleep(0.02)
            return jobs, time.monotonic() - start

        try:
            send([0] * workers * 4)  # Every worker has its language model now
            _, took = send(list(range(len(narratives))))  # How fast is it about?
            rounds = max(1, round(SECONDS / took))
            jobs, took = send(list(range(len(narratives))) * rounds)
            used = memory(daemon.pid)
        finally:
            daemon.terminate()
            daemon.wait()
            queue.client.delete("fr:queue:jobs")
        different = 0
        for job_id, i in jobs.items():
            job = store.get_job(job_id)
            made = json.loads(Path(job.report_path).read_text(encoding="utf-8")) if job and job.report_path else None
            different += said(made) != expected[i]
        return len(jobs) / took * 60, used, different


def main() -> None:
    redis = os.environ.get("REDIS_URL")
    if not redis:
        raise SystemExit("Set REDIS_URL to a Redis database that nothing else uses")
    cores = len(os.sched_getaffinity(0))
    wanted = sys.argv[1:] or ["processes:1", f"processes:{max(1, cores - 1)}", f"processes:{cores}", f"threads:{cores}"]
    narratives = texts()
    expected = alone(narratives)
    unlocked = getattr(sys.flags, "gil", None) == 0
    print(f"{cores} cores, Python {platform.python_version()}{', without its lock' if unlocked else ''}, "
          f"{len(narratives)} narratives\n")
    print("| Workers | Reports a minute | Memory | Reports that differ |\n|---|---|---|---|")
    for each in wanted:
        pool, _, number = each.partition(":")
        rate, used, different = measure(redis, pool, int(number), narratives, expected)
        print(f"| {number} {pool} | {rate:.0f} | {used} MB | {different} |", flush=True)


if __name__ == "__main__":
    main()
