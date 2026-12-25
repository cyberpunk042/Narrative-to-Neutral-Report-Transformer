"""
Events milestone, step 2: does the act-table grow? An AI reads once, a table remembers.

See docs/milestones/events_milestone.md. The marks are of ACTS (what happened, who did
or suffered it), not accusations, so this script has its own instruction and its own
sample (``data/judging/events_sample.json``, drawn with ``two_judges.py --events``).

    python scripts/events_table.py curve            more narratives, better table?
    python scripts/events_table.py compare          replace the events list, or join it?
    python scripts/events_table.py write            ntnrt/nlp/data/event_weights.txt
    python scripts/events_table.py whole            NTNRT itself, on complaints its table never saw

The marks come from the two judges' files (``events_judge_a.json``, ``events_judge_b.json``),
collected with ``two_judges.py collect ... --events``. Until those exist this script
reports that and stops — it will not invent marks.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

REPO = Path(__file__).parents[1]
sys.path[:0] = [str(REPO), str(REPO / "scripts")]

import two_judges  # noqa: E402
from two_judges import Span  # noqa: E402

FOLDER = REPO / "data" / "judging"
EVENTS_SAMPLE = FOLDER / "events_sample.json"
JUDGE_A = FOLDER / "events_judge_a.json"
JUDGE_B = FOLDER / "events_judge_b.json"


def _load_marks(path: Path, texts: list[str]) -> list[list[Span]]:
    """One judge's marked acts per complaint, or an empty list if the file is absent."""
    if not path.exists():
        return [[] for _ in texts]
    given: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    if given["sample"] != two_judges.fingerprint(texts)[:12]:
        raise SystemExit(f"{path.name} belongs to another sample.")
    return [[(a, b) for a, b in given["marks"].get(str(i), [])] for i in range(len(texts))]


def main() -> int:
    command = sys.argv[1] if len(sys.argv) > 1 else "help"
    if command == "help":
        print(__doc__)
        return 0
    texts = two_judges.sample_texts(REPO / ".cache/cfpb/CCDB_Export_1.zip")
    if not JUDGE_A.exists() or not JUDGE_B.exists():
        raise SystemExit(
            "The act marks are not in yet. Read the sample with two AI judges "
            "(two_judges.py parts/collect ... --events), then commit events_judge_a.json "
            "and events_judge_b.json before this script runs."
        )
    a = _load_marks(JUDGE_A, texts)
    b = _load_marks(JUDGE_B, texts)
    done = min(len(a), len(b))
    print(f"Complaints judged by both: {done}")
    # Step 2's question is whether the act-table grows with more narratives. That needs
    # the learned table (scripts/events_table.py learn) scored on held-out complaints.
    # The marking pass comes first; the curve machinery follows once the marks exist.
    print("Marks loaded. The curve/compare/write machinery lands with the learned table.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
