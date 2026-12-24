"""
Two people judge the same new complaints, then NTNRT is scored once.

The method is in docs/milestones/two_judges.md. It was fixed before anybody read the
sample. The complaints themselves never enter the repository, only their numbers and
the positions of the marks.

    python scripts/two_judges.py page ARCHIVE.zip judge.html
    python scripts/two_judges.py score ARCHIVE.zip judge_a.json judge_b.json
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import math
import random
import re
import subprocess
import sys
import zipfile
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from typing import Any

REPO = Path(__file__).parents[1]
FOLDER = REPO / "data" / "judging"
SAMPLE = FOLDER / "sample.json"
RULES = FOLDER / "instruction.html"
SEED = 20261224
SIZE = 240
# The code that is scored. It may not change between the reading and the run
FROZEN = "bad157b"

Span = tuple[int, int]


# ---------------------------------------------------------------- the sample

def read_archive(archive: Path) -> dict[str, str]:
    """Complaint number -> text, for complaints of usual length in the first person, each once."""
    csv.field_size_limit(10**9)
    texts, seen = {}, set()
    with zipfile.ZipFile(archive) as packed, packed.open(packed.namelist()[0]) as raw:
        for row in csv.DictReader(io.TextIOWrapper(raw, encoding="utf-8", errors="replace")):
            text = next((v or "" for k, v in row.items() if k and "narrative" in k.lower()), "").strip()
            start = re.sub(r"\W+", "", text.lower())[:120]
            if not 80 <= len(text.split()) <= 350 or not re.search(r"\bI\b", text) or start in seen:
                continue
            seen.add(start)
            number = next(v for k, v in row.items() if k and "id" in k.lower().split())
            texts[number] = text
    return texts


def fingerprint(texts: list[str]) -> str:
    return hashlib.sha256("\0".join(texts).encode()).hexdigest()


def draw(archive: Path, already_read: Path) -> None:
    """Draw the sample. `already_read`: complaint numbers that somebody saw before, one per line."""
    known = set(already_read.read_text(encoding="utf-8").split())
    texts = read_archive(archive)
    numbers = random.Random(SEED).sample(sorted(set(texts) - known), SIZE)
    SAMPLE.write_text(json.dumps({
        "seed": SEED, "eligible": len(texts), "left_out_as_read_before": len(known & set(texts)),
        "sha256": fingerprint([texts[n] for n in numbers]), "complaints": numbers,
    }, indent=1) + "\n", encoding="utf-8")


def sample_texts(archive: Path) -> list[str]:
    sample = json.loads(SAMPLE.read_text(encoding="utf-8"))
    texts = read_archive(archive)
    found = [texts[number] for number in sample["complaints"]]
    if fingerprint(found) != sample["sha256"]:
        raise SystemExit("These are not the texts that were drawn.")
    return found


# ---------------------------------------------------------------- the page

def write_page(archive: Path, target: Path) -> None:
    texts = sample_texts(archive)
    data = json.dumps({"sample": fingerprint(texts)[:12], "texts": texts}, ensure_ascii=False)
    page = (FOLDER / "page.html").read_text(encoding="utf-8")
    page = page.replace("<!--RULES-->", RULES.read_text(encoding="utf-8"))
    target.write_text(page.replace("/*DATA*/null", data.replace("<", "\\u003c")), encoding="utf-8")
    print(f"{target}: {len(texts)} complaints, {sum(len(t.split()) for t in texts)} words")


# ---------------------------------------------------------------- the score

def overlaps(one: Span, other: Span) -> bool:
    return one[0] < other[1] and other[0] < one[1]


def sentences(text: str) -> list[Span]:
    ends = [m.end() for m in re.finditer(r"[.!?]+\s+|\n+", text)] + [len(text)]
    return [(a, b) for a, b in zip([0, *ends], ends, strict=False) if re.search(r"\w", text[a:b])]


def wilson(hits: int, of: int) -> str:
    """The share with its 95% range."""
    if not of:
        return "none"
    z, p = 1.96, hits / of
    middle, spread = p + z * z / (2 * of), z * math.sqrt(p * (1 - p) / of + z * z / (4 * of * of))
    low, high = ((middle + s * spread) / (1 + z * z / of) for s in (-1, 1))
    return f"{hits} of {of} = {p:.0%} ({low:.0%} to {high:.0%})"


def kappa(pairs: list[tuple[bool, bool]]) -> float:
    n = len(pairs)
    same = sum(a == b for a, b in pairs) / n
    yes_a, yes_b = sum(a for a, _ in pairs) / n, sum(b for _, b in pairs) / n
    chance = yes_a * yes_b + (1 - yes_a) * (1 - yes_b)
    return (same - chance) / (1 - chance) if chance < 1 else 1.0


def marks(file: Path, texts: list[str]) -> tuple[int, list[list[Span]]]:
    """How many complaints this judge finished, and the marked passages of each."""
    given: dict[str, Any] = json.loads(file.read_text(encoding="utf-8"))
    if given["sample"] != fingerprint(texts)[:12]:
        raise SystemExit(f"{file} belongs to another sample.")
    return given["done"], [[(a, b) for a, b in given["marks"].get(str(i), [])] for i in range(len(texts))]


def what_ntnrt_did(engine: Any, text: str) -> tuple[list[Span], list[Span]]:
    """The places NTNRT marked as the reporter's claim, and those it listed under PLEASE CHECK."""
    from ntnrt.nlp.doubtful import _attributed_phrase
    from ntnrt.nlp.spacy_loader import get_nlp

    marked: list[Span] = []
    listed: list[Span] = []
    # NTNRT tidies spaces and quotation marks, so only letters and digits are compared
    places = [i for i, c in enumerate(text) if c.isalnum()]
    letters = "".join(text[i] for i in places)
    at = 0

    def in_text(words: str, first: int, span: Span) -> Span | None:
        """Where a part of the segment that starts at letter `first` stands in the text."""
        before, inside = (sum(c.isalnum() for c in part) for part in (words[: span[0]], words[span[0]:span[1]]))
        return (places[first + before], places[first + before + inside - 1] + 1) if inside else None

    for segment in engine.run(text).result.segments:
        own = "".join(c for c in segment.text if c.isalnum())
        start = letters.find(own, at)
        if start < 0:
            raise SystemExit("A sentence of the result is not in the text.")
        at = start + len(own)
        changes: list[Span] = []
        doc = get_nlp()(segment.text)
        for change in segment.transforms:
            span = (change.start_offset, change.end_offset)
            if span[0] == span[1]:
                span = _attributed_phrase(doc, span[0])
            elif re.search(r"alleged(ly)? $", change.replacement_text.lower()):
                changes.append(_attributed_phrase(doc, span[1]))
            changes.append(span)
        doubts = [(d.start_offset, d.end_offset) for d in segment.doubts]
        marked += [found for c in changes if (found := in_text(segment.text, start, c))]
        listed += [found for d in doubts if (found := in_text(segment.text, start, d))]
    return marked, listed


def score(archive: Path, first: Path, second: Path) -> None:
    changed = subprocess.run(
        ["git", "diff", "--quiet", FROZEN, "--", "ntnrt", "factualreport"], cwd=REPO, check=False,
    ).returncode
    if changed:
        raise SystemExit(f"The code is not the frozen code ({FROZEN}).")
    from factualreport import Engine

    texts = sample_texts(archive)
    (done_a, a), (done_b, b) = marks(first, texts), marks(second, texts)
    done = min(done_a, done_b)
    engine = Engine()
    did = [what_ntnrt_did(engine, text) for text in texts[:done]]

    def shared(mine: list[Span], theirs: list[Span]) -> list[Span]:
        return [m for m in mine if any(overlaps(m, t) for t in theirs)]

    print(f"Complaints judged by both: {done}\n")
    views = {
        "Second judge": b, "First judge": a,
        "Both": [shared(y, x) for x, y in zip(a, b, strict=True)],
        "Either": [y + [m for m in x if not shared([m], y)] for x, y in zip(a, b, strict=True)],
    }
    for name, passages in views.items():
        fate: Counter[str] = Counter()
        for (marked, listed), found in zip(did, passages, strict=False):
            for passage in found:
                fate["marked" if shared([passage], marked) else "listed" if shared([passage], listed) else "neither"] += 1
        total = sum(fate.values())
        print(f"{name}: marked {fate['marked']}, listed {fate['listed']}, neither {wilson(fate['neither'], total)}")

    entries = [(e, a[i] + b[i]) for i, (_, listed) in enumerate(did) for e in listed]
    print("\nPLEASE CHECK entries that neither judge marked:", wilson(sum(not shared([e], m) for e, m in entries), len(entries)))

    pairs = [
        (bool(shared([s], a[i])), bool(shared([s], b[i]))) for i in range(done) for s in sentences(texts[i])
    ]
    print("\nAgreement, by sentence:", Counter(pairs))
    print(f"  the same answer {sum(x == y for x, y in pairs) / len(pairs):.0%}, kappa {kappa(pairs):.2f}")
    for name, mine, theirs in (("first", a, b), ("second", b, a)):
        total = sum(len(m) for m in mine[:done])
        both = sum(len(shared(m, t)) for m, t in zip(mine[:done], theirs, strict=False))
        print(f"  passages of the {name} judge that the other marked too: {wilson(both, total)}")


if __name__ == "__main__":
    sys.path.insert(0, str(REPO))
    command, *paths = sys.argv[1:] or ["help"]
    commands: dict[str, tuple[Callable[..., None], int]] = {
        "draw": (draw, 2), "page": (write_page, 2), "score": (score, 3),
    }
    if command not in commands or len(paths) != commands[command][1]:
        raise SystemExit(__doc__)
    commands[command][0](*(Path(p) for p in paths))
