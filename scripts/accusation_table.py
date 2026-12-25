"""
Does a table of word weights find accusations, and does it get better with more complaints?

Step 1 of docs/milestones/accusation_milestone.md. NTNRT does not use this yet. Needs
scikit-learn, and the archive that scripts/two_judges.py reads.

    python scripts/accusation_table.py curve ARCHIVE.zip
"""

from __future__ import annotations

import json
import multiprocessing
import random
import re
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Any

REPO = Path(__file__).parents[1]
sys.path[:0] = [str(REPO), str(REPO / "scripts")]

import two_judges  # noqa: E402
from two_judges import Span, overlaps  # noqa: E402

FOLDS = 5
DIVISIONS = (1, 2, 3)  # The complaints are divided three times; the mean counts
AT_LEAST = 3  # A pattern must stand in so many complaints
LENGTHS = (0.4, 0.6, 0.8, 1.2)  # Entries per report
SIZES = (60, 120, 240, 480, 960)  # And all there are

_WORD = re.compile(r"[A-Za-z]+(?:\s?'\s?[a-z]+)?|\{?\$[\d.,]+\}?|\d+|[.!?;,:()\"]")
Word = tuple[int, int, str]
Table = dict[str, float]


@dataclass
class Complaint:
    text: str
    first: list[Span]  # Marks of the first judge; none if only one judge read it
    teacher: list[Span]  # Marks of the second judge, or of the AI that only teaches
    marked: list[Span]  # What NTNRT marks as the reporter's claim
    listed: list[Span]  # What NTNRT lists under PLEASE CHECK today


# ---------------------------------------------------------------- the table

def words_of(text: str) -> list[Word]:
    return [(m.start(), m.end(), re.sub(r"\s", "", m.group().lower())) for m in _WORD.finditer(text)]


def patterns(words: list[Word], k: int) -> Table:
    """What the table can know about word `k`: itself, its letter groups and its neighbours."""
    def at(j: int) -> str:
        return words[j][2] if 0 <= j < len(words) else "_"

    word = at(k)
    found: Table = {f"w={word}": 1}
    framed = f"<{word}>"
    for n in (3, 4, 5):
        for i in range(len(framed) - n + 1):
            found[f"c={framed[i:i + n]}"] = 0.5
    for d in (-3, -2, -1, 1, 2, 3):
        found[f"{d}={at(k + d)}"] = 1
    for d in range(-6, 7):
        if d:
            found[f"near={at(k + d)}"] = 0.5
    found[f"b={at(k - 1)} {word}"] = 1
    found[f"b2={word} {at(k + 1)}"] = 1
    found[f"t={at(k - 2)} {at(k - 1)} {word}"] = 1
    return found


def learn(complaints: list[Complaint]) -> tuple[Any, Any]:
    from sklearn.feature_extraction import DictVectorizer
    from sklearn.linear_model import LogisticRegression

    everything, answers = [], []
    in_complaints: Counter[str] = Counter()
    for complaint in complaints:
        words = words_of(complaint.text)
        rows = [patterns(words, k) for k in range(len(words))]
        in_complaints.update({p for row in rows for p in row})
        everything += rows
        answers += [any(overlaps((w[0], w[1]), t) for t in complaint.teacher) for w in words]
    rows = [{p: v for p, v in row.items() if in_complaints[p] >= AT_LEAST} for row in everything]
    names, model = DictVectorizer(), LogisticRegression(max_iter=300)
    model.fit(names.fit_transform(rows), answers)
    return names, model


def chances(table: tuple[Any, Any], text: str) -> list[float]:
    names, model = table
    words = words_of(text)
    if not words:
        return []
    chance: list[float] = model.predict_proba(names.transform([patterns(words, k) for k in range(len(words))]))[:, 1].tolist()
    return chance


def entries(complaint: Complaint, chance: list[float], threshold: float) -> list[Span]:
    """The passages the table lists. What NTNRT marks in the sentence already is left out."""
    found: list[Span] = []
    for (start, end, word), value in zip(words_of(complaint.text), chance, strict=True):
        if value < threshold or not re.search(r"\w", word):
            continue
        if found and start - found[-1][1] <= 2:
            found[-1] = (found[-1][0], end)
        else:
            found.append((start, end))
    return [f for f in found if not any(overlaps(f, m) for m in complaint.marked)]


# ---------------------------------------------------------------- the score

def score(complaints: list[Complaint], lists: list[list[Span]]) -> dict[str, float]:
    """`lists`: the entries under PLEASE CHECK for each complaint."""
    count: Counter[str] = Counter()
    for complaint, listed in zip(complaints, lists, strict=True):
        shown = complaint.marked + listed
        for passage in complaint.teacher:
            both = any(overlaps(passage, f) for f in complaint.first)
            missed = not any(overlaps(passage, s) for s in shown)
            count.update(teacher=1, teacher_missed=missed, both=both, both_missed=both and missed)
        judged = complaint.first + complaint.teacher
        count.update(entries=len(listed), useless=sum(not any(overlaps(e, j) for j in judged) for e in listed))
    return {
        "per report": count["entries"] / len(complaints),
        "missed, second judge": count["teacher_missed"] / count["teacher"],
        "missed, both judges": count["both_missed"] / count["both"],
        "useless": count["useless"] / max(1, count["entries"]),
    }


def at_length(complaints: list[Complaint], chance: list[list[float]], length: float) -> list[list[Span]]:
    """The lists for the threshold that gives `length` entries per report."""
    low, high = 0.0, 1.0
    for _ in range(14):
        middle = (low + high) / 2
        lists = [entries(c, x, middle) for c, x in zip(complaints, chance, strict=True)]
        if sum(map(len, lists)) / len(complaints) > length:
            low = middle
        else:
            high = middle
    return [entries(c, x, high) for c, x in zip(complaints, chance, strict=True)]


# ---------------------------------------------------------------- the curve

_JUDGED: list[Complaint] = []
_MORE: list[Complaint] = []


def _what_ntnrt_did(text: str) -> tuple[list[Span], list[Span]]:
    from factualreport import Engine
    return two_judges.what_ntnrt_did(Engine(), text)


def one_division(size: int, division: int) -> list[dict[str, float]]:
    """Every judged complaint is scored by a table made from others, `size` of them."""
    chooser = random.Random(division)
    order = list(range(len(_JUDGED)))
    chooser.shuffle(order)
    chance: list[list[float]] = [[] for _ in _JUDGED]
    for fold in range(FOLDS):
        tested = order[fold::FOLDS]
        others = [_JUDGED[i] for i in order if i not in set(tested)] + _MORE
        chooser.shuffle(others)
        table = learn(others[:size])
        for i in tested:
            chance[i] = chances(table, _JUDGED[i].text)
    return [score(_JUDGED, at_length(_JUDGED, chance, length)) for length in LENGTHS]


def load(archive: Path, pool: ProcessPoolExecutor) -> None:
    folder, texts = two_judges.FOLDER, two_judges.read_archive(archive)
    for sample, first, second in (
        ("sample.json", "judge_a.json", "judge_b.json"),
        ("sample2.json", "judge_a2.json", "judge_b2.json"),
        ("learn.json", None, "learn_marks.json"),
    ):
        drawn = json.loads((folder / sample).read_text(encoding="utf-8"))
        own = [texts[n] for n in drawn["complaints"]]
        if not (folder / second).exists():
            continue
        if two_judges.fingerprint(own) != drawn["sha256"]:
            raise SystemExit("These are not the texts that were drawn.")
        teacher = two_judges.marks(folder / second, own)[1]
        if first is None:
            _MORE.extend(Complaint(t, [], m, [], []) for t, m in zip(own, teacher, strict=True))
            continue
        did = pool.map(_what_ntnrt_did, own, chunksize=10)
        by_first = two_judges.marks(folder / first, own)[1]
        for number, *rest, (marked, listed) in zip(drawn["complaints"], own, by_first, teacher, did, strict=True):
            if number not in two_judges.READ_BEFORE_IN_SECOND:
                _JUDGED.append(Complaint(*rest, marked, listed))


def show(name: str, result: dict[str, float]) -> None:
    print(f"{name:34}" + "".join(
        f"{k} {v:.2f}   " if k == "per report" else f"{k} {v:.1%}   " for k, v in result.items()))


def curve(archive: Path) -> None:
    with ProcessPoolExecutor(4) as pool:
        load(archive, pool)
    print(f"{len(_JUDGED)} judged complaints, {len(_MORE)} more to learn from\n")
    show("today", score(_JUDGED, [c.listed for c in _JUDGED]))
    everything = len(_JUDGED) * (FOLDS - 1) // FOLDS + len(_MORE)
    sizes = [*(s for s in SIZES if s < everything), everything]
    jobs = [(size, division) for size in sizes[::-1] for division in DIVISIONS]
    # Copies of this process, because they need the loaded complaints
    with ProcessPoolExecutor(3, mp_context=multiprocessing.get_context("fork")) as pool:
        results = dict(zip(jobs, pool.map(one_division, *zip(*jobs, strict=True)), strict=True))
    for size in sizes:
        for nth in range(len(LENGTHS)):
            runs = [results[size, division][nth] for division in DIVISIONS]
            show(f"learned from {size:4}", {k: sum(r[k] for r in runs) / len(runs) for k in runs[0]})
    print("\nThe three divisions, all complaints, 0.80 entries:")
    for division in DIVISIONS:
        show(f"  {division}", results[everything, division][LENGTHS.index(0.8)])


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] != "curve":
        raise SystemExit(__doc__)
    curve(Path(sys.argv[2]))
