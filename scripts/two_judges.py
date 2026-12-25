"""
Two people judge the same new complaints, then NTNRT is scored once.

The method is in docs/milestones/two_judges.md, for the second sample in
two_judges_again.md, and for the third in accusation_milestone.md. Each was fixed before
anybody read the sample. The complaints themselves never enter the repository, only
their numbers and the positions of the marks.

    python scripts/two_judges.py page ARCHIVE.zip judge.html
    python scripts/two_judges.py parts ARCHIVE.zip FOLDER          (for a judge that reads files)
    python scripts/two_judges.py collect ARCHIVE.zip marks.txt judge.json
    python scripts/two_judges.py score ARCHIVE.zip judge_a.json judge_b.json

Put "--second" or "--third" at the end for those samples, "--stories" for the invented
stories (ARCHIVE is then data/eval/step4), "--learn" or "--learn2" for the
complaints that scripts/accusation_table.py learns from.
"""

from __future__ import annotations

import csv
import hashlib
import html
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
# The code that is scored. It may not change between the reading and the run. For the second
# sample also the code of the first test, on the same marks: did the rules since then help?
FROZEN = ["bad157b"]
SECOND_SAMPLE = FOLDER / "sample2.json"
FROZEN_FOR_SECOND = ["1269070", "bad157b"]
# Complaints of the sample that were read before it was drawn. They are not scored
READ_BEFORE: set[str] = set()
READ_BEFORE_IN_SECOND = {"2888941"}
LEARN_SAMPLE = FOLDER / "learn.json"
SECOND_LEARN_SAMPLE = FOLDER / "learn2.json"
# Step 3 of the accusation milestone: with the table of word weights, and before it
THIRD_SAMPLE = FOLDER / "sample3.json"
STORIES = FOLDER / "stories.json"
FROZEN_FOR_THIRD = ["618e938", "f6f9b66"]
# Events milestone, step 2: the act-marking sample and its own instruction. The marks
# are of ACTS (what happened), not accusations, so this sample has its own rules file
# and is not scored against the accusation code.
EVENTS_SAMPLE = FOLDER / "events_sample.json"
EVENTS_RULES = FOLDER / "events_instruction.html"

Span = tuple[int, int]


# ---------------------------------------------------------------- the sample

def read_archive(archive: Path) -> dict[str, str]:
    """Complaint number -> text, for complaints of usual length in the first person, each once."""
    if archive.is_dir():
        return read_stories(archive)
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


def read_stories(folder: Path) -> dict[str, str]:
    """The invented stories. The writer began some again; the last version counts."""
    return {
        f"{file.stem}/{story['id']}": story["text"].strip()
        for file in sorted(folder.glob("*.json")) for story in json.loads(file.read_text(encoding="utf-8"))
    }


def fingerprint(texts: list[str]) -> str:
    return hashlib.sha256("\0".join(texts).encode()).hexdigest()


def draw(archive: Path, already_read: Path) -> None:
    """Draw the sample. `already_read`: complaint numbers that somebody saw before, one per line."""
    known = set(already_read.read_text(encoding="utf-8").split())
    texts = read_archive(archive)
    numbers = random.Random(SEED).sample(sorted(set(texts) - known), SIZE or len(texts))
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


def on_one_line(text: str) -> tuple[str, list[int]]:
    """The text with single spaces, and where each of its characters stands in the original."""
    places = [i for i, c in enumerate(text) if not c.isspace() or (i and not text[i - 1].isspace())]
    return "".join(" " if text[i].isspace() else text[i] for i in places), places


def write_parts(archive: Path, folder: Path) -> None:
    """The instruction and the texts as plain files, one text a line, 40 in each."""
    texts = sample_texts(archive)
    folder.mkdir(parents=True, exist_ok=True)
    rules = RULES.read_text(encoding="utf-8")
    if archive.is_dir():
        rules = "<p>These are statements about the police, work, housing and similar matters.</p>\n" + rules.split("\n", 1)[1]
    rules = re.sub(r"</?mark>", lambda m: "]" if "/" in m.group() else "[", rules)
    rules = re.sub(r"</t[dh]><t[dh]>", " | ", rules)
    rules = "\n".join(line for line in rules.splitlines() if "judge_a.json" not in line)
    (folder / "instruction.txt").write_text(html.unescape(re.sub(r"<[^>]+>", "", rules)), encoding="utf-8")
    for part in range(0, len(texts), 40):
        lines = [f"#{i} {on_one_line(t)[0]}\n" for i, t in enumerate(texts[part : part + 40], part)]
        (folder / f"part{part // 40}.txt").write_text("".join(lines), encoding="utf-8")


def collect(archive: Path, lines: Path, target: Path) -> None:
    """Turn lines like "12|the landlord [lied] to me" into positions."""
    texts = sample_texts(archive)
    read = [on_one_line(t) for t in texts]
    found: dict[int, list[Span]] = {}
    wrong = []
    for line in filter(None, lines.read_text(encoding="utf-8").splitlines()):
        number, words = line.split("|", 1)
        match = re.fullmatch(r"([^\[\]]*)\[([^\[\]]+)\]([^\[\]]*)", words)
        text, places = read[int(number)]
        whole = "".join(match.groups()) if match else ""
        if not match or text.count(whole) != 1:
            wrong.append(line)
            continue
        start = text.index(whole) + len(match[1])
        found.setdefault(int(number), []).append((places[start], places[start + len(match[2]) - 1] + 1))
    for number, spans in found.items():
        spans.sort()
        wrong += [f"{number}: marks overlap" for a, b in zip(spans, spans[1:], strict=False) if overlaps(a, b)]
    if wrong:
        raise SystemExit("These lines fit no place, or more than one:\n" + "\n".join(wrong))
    target.write_text(json.dumps({
        "sample": fingerprint(texts)[:12], "done": len(texts),
        "marks": {str(n): found[n] for n in sorted(found)},
    }, separators=(",", ":")) + "\n", encoding="utf-8")
    print(f"{sum(map(len, found.values()))} marks in {len(found)} complaints")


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

    result = engine.run(text).result
    if not result.segments or not result.rendered_text:
        raise SystemExit("NTNRT gave no report.")
    for segment in result.segments:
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
    same = [code for code in FROZEN if not subprocess.run(
        ["git", "diff", "--quiet", code, "--", "ntnrt", "factualreport"], cwd=REPO, check=False,
    ).returncode]
    if not same:
        raise SystemExit(f"The code is not the frozen code ({' or '.join(FROZEN)}).")
    print(f"Code: {same[0]}")
    from factualreport import Engine

    texts = sample_texts(archive)
    (done_a, a), (done_b, b) = marks(first, texts), marks(second, texts)
    done = min(done_a, done_b)
    numbers = json.loads(SAMPLE.read_text(encoding="utf-8"))["complaints"]
    keep = [i for i in range(done) if numbers[i] not in READ_BEFORE]
    texts, a, b = ([them[i] for i in keep] for them in (texts, a, b))
    done = len(keep)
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
    print(f"\nEntries per report: {len(entries) / done:.2f}", end="")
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
    if "--second" in paths:
        paths.remove("--second")
        SAMPLE, FROZEN, READ_BEFORE = SECOND_SAMPLE, FROZEN_FOR_SECOND, READ_BEFORE_IN_SECOND
    if "--third" in paths:
        paths.remove("--third")
        SAMPLE, SEED, FROZEN = THIRD_SAMPLE, 20261228, FROZEN_FOR_THIRD
    if "--stories" in paths:
        paths.remove("--stories")
        SAMPLE, SEED, SIZE, FROZEN = STORIES, 20261229, 0, FROZEN_FOR_THIRD
    if "--learn" in paths:
        paths.remove("--learn")
        SAMPLE, SEED, SIZE, FROZEN = LEARN_SAMPLE, 20261226, 960, []
    if "--learn2" in paths:
        paths.remove("--learn2")
        SAMPLE, SEED, SIZE, FROZEN = SECOND_LEARN_SAMPLE, 20261227, 960, []
    if "--events" in paths:
        paths.remove("--events")
        SAMPLE, RULES, SEED, SIZE, FROZEN = EVENTS_SAMPLE, EVENTS_RULES, 20261225, 720, []
    commands: dict[str, tuple[Callable[..., None], int]] = {
        "draw": (draw, 2), "page": (write_page, 2), "parts": (write_parts, 2),
        "collect": (collect, 3), "score": (score, 3),
    }
    if command not in commands or len(paths) != commands[command][1]:
        raise SystemExit(__doc__)
    commands[command][0](*(Path(p) for p in paths))
