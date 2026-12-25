"""Assemble the six judge mark files into one events_judge_a.txt, then collect.

Run after all six data/judging/events_marks/judge_a_p*.txt files exist:

    .venv/bin/python scripts/events_collect.py

It concatenates the part files in order (so complaint numbers stay unique and the
collect script's line->position mapping holds), writes events_judge_a.txt, then runs
two_judges.py collect --events to turn the lines into events_judge_a.json.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).parents[1]
MARKS = REPO / "data" / "judging" / "events_marks"
OUT = REPO / "data" / "judging" / "events_judge_a.txt"
ARCHIVE = REPO / ".cache" / "cfpb" / "CCDB_Export_1.zip"

PARTS = [f"judge_a_p{a}-{b}.txt" for a, b in ((0, 2), (3, 5), (6, 8), (9, 11), (12, 14), (15, 17))]


def main() -> int:
    missing = [p for p in PARTS if not (MARKS / p).exists()]
    if missing:
        raise SystemExit(f"Missing mark files: {', '.join(missing)}")
    lines: list[str] = []
    for name in PARTS:
        text = (MARKS / name).read_text(encoding="utf-8")
        lines += [ln for ln in text.splitlines() if ln.strip()]
    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"assembled {len(lines)} mark lines -> {OUT.name}")
    cmd = [
        sys.executable, str(REPO / "scripts" / "two_judges.py"), "collect",
        str(ARCHIVE), str(OUT), str(REPO / "data" / "judging" / "events_judge_a.json"),
        "--events",
    ]
    result = subprocess.run(cmd, cwd=REPO)
    return result.returncode


if __name__ == "__main__":
    raise SystemExit(main())
