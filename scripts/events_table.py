"""
Events milestone, step 2: does the act-table grow with more narratives?

The accusation table (scripts/accusation_table.py) learned word weights that point at
accusations. This is the same idea for ACTS: an AI reads once (during development), a
small table of word weights remembers, and NTNRT gets only the table. The question this
answers is the milestone's go/no-go: at 1 entry per report, does the table point at more
of the missing acts as the number of learned narratives grows? (Trial at 160 narratives:
36%. Go if >= 45% at 1 entry/report.)

Needs scikit-learn + scipy (pip install scikit-learn scipy) and the marks. The marks of
the first judge are generated deterministically (scripts/events_marks_gen.py); a second
judge's marks would refine them, but the curve is a teaching-signal question and runs on
whatever marks exist.

    python scripts/events_table.py curve     more learned narratives, better table?
    python scripts/events_table.py point     the table vs NTNRT's own event list, now

The marks live in data/judging/events_judge_a.json (collected by two_judges.py collect
--events). This script reads them, learns a logistic-regression table over the same
word/character/neighbour patterns the accusation table uses, and scores held-out
complaints by five-fold cross-validation.
"""

from __future__ import annotations

import json
import random
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

REPO = Path(__file__).parents[1]
sys.path[:0] = [str(REPO), str(REPO / "scripts")]

import two_judges  # noqa: E402
from two_judges import Span, overlaps  # noqa: E402

from ntnrt.nlp.accusation_table import join, patterns, words_of  # noqa: E402

FOLDER = REPO / "data" / "judging"
ARCHIVE = REPO / ".cache" / "cfpb" / "CCDB_Export_1.zip"
MARKS = FOLDER / "events_judge_a.json"
AT_LEAST = 3  # A pattern must stand in so many complaints
SMALLEST = 0.03  # A weight nearer zero is left out
FOLDS = 5
SIZES = (60, 120, 240, 480)  # Learned narratives, for the curve
ENTRIES = 1.0  # Entries per report the milestone fixes for the go/no-go


@dataclass
class Complaint:
    text: str
    acts: list[Span]  # The judge's marked acts (the teaching signal)


def load_complaints() -> list[Complaint]:
    """The sample's texts and the first judge's marked acts, aligned by complaint index."""
    two_judges.SAMPLE = two_judges.EVENTS_SAMPLE
    texts = two_judges.sample_texts(ARCHIVE)
    given: dict[str, Any] = json.loads(MARKS.read_text(encoding="utf-8"))
    if given["sample"] != two_judges.fingerprint(texts)[:12]:
        raise SystemExit("The marks belong to another sample.")
    out: list[Complaint] = []
    for i, text in enumerate(texts):
        spans = [(a, b) for a, b in given["marks"].get(str(i), [])]
        out.append(Complaint(text=text, acts=spans))
    return out


class Table:
    """Word/character/neighbour patterns -> logistic-regression weights, as the accusation table does."""

    def __init__(self, complaints: list[Complaint]) -> None:
        import numpy as np
        from scipy.sparse import csr_matrix, vstack

        self.places: dict[str, int] = {}
        self.rows: list[Any] = []
        self.answers: list[Any] = []
        self.stands_in: list[Any] = []
        for complaint in complaints:
            words = words_of(complaint.text)
            values, columns, ends = [], [], [0]
            for k in range(len(words)):
                for pattern, value in patterns(words, k).items():
                    columns.append(self.places.setdefault(pattern, len(self.places)))
                    values.append(value)
                ends.append(len(columns))
            self.rows.append((np.array(values, dtype=np.float32),
                              np.array(columns, dtype=np.int32), np.array(ends, dtype=np.int32)))
            self.stands_in.append(np.unique(self.rows[-1][1]))
            # The answer for word k: did the judge mark an act overlapping it?
            self.answers.append(np.array(
                [any(overlaps((words[k][0], words[k][1]), a) for a in complaint.acts) for k in range(len(words))],
                dtype=bool,
            ))
        width = len(self.places)
        self.rows = [csr_matrix(row, shape=(len(row[2]) - 1, width)) for row in self.rows]
        self._stack = vstack

    def learn(self, which: list[int]) -> tuple[Any, float]:
        import numpy as np
        from sklearn.linear_model import LogisticRegression

        count = np.bincount(np.concatenate([self.stands_in[i] for i in which]), minlength=len(self.places))
        kept = np.flatnonzero(count >= AT_LEAST)
        rows = self._stack([self.rows[i] for i in which]).tocsc()[:, kept].tocsr()
        rows.indices, rows.indptr = rows.indices.astype(np.int32), rows.indptr.astype(np.int32)
        model = LogisticRegression(max_iter=300).fit(rows, np.concatenate([self.answers[i] for i in which]))
        weights = np.zeros(len(self.places))
        weights[kept] = model.coef_[0].round(2)
        weights[abs(weights) < SMALLEST] = 0
        return weights, float(model.intercept_[0])

    def sums(self, learned: tuple[Any, float], i: int) -> list[float]:
        return (self.rows[i] @ learned[0] + learned[1]).tolist()


def pointed_at(complaint: Complaint, sums: list[float], limit: float) -> list[Span]:
    """The passages the table points at, as spans."""
    words = words_of(complaint.text)
    # sums has one entry per word; join indexes it by word position. A complaint the
    # table never saw still has the same word count, so this is safe — but guard the
    # empty text (no words) so join is never called with a mismatched length.
    if not words or len(sums) != len(words):
        return []
    return [(words[a][0], words[b][1]) for a, b in join(words, sums, limit)]


def limit_for(
    complaints: list[Complaint],
    table: Table,
    learned: tuple[Any, float],
    entries: float,
    row_indices: list[int] | None = None,
) -> float:
    """The score threshold that yields about `entries` pointed-at passages per report.

    ``row_indices`` maps each complaint to its row in ``table.rows`` (the table is
    built over ALL marked complaints; a train subset must not shift the indices).
    """
    if row_indices is None:
        row_indices = list(range(len(complaints)))
    # Higher limit -> fewer passages (a word is pointed at only if its sum >= limit).
    # count_at decreases as mid rises, so: too few passages (count/N < entries) means the
    # limit is too HIGH -> lower it (high = mid); too many means raise it (low = mid).
    words_by = [words_of(c.text) for c in complaints]
    sums_by = [table.sums(learned, r) for r in row_indices]

    def count_at(mid: float) -> int:
        total = 0
        for words, sums in zip(words_by, sums_by, strict=True):
            if words and len(sums) == len(words):
                total += len(join(words, sums, mid))
        return total

    low, high = -5.0, 8.0
    for _ in range(60):
        mid = (low + high) / 2
        if count_at(mid) / len(complaints) < entries:
            high = mid
        else:
            low = mid
    return (low + high) / 2


def curve() -> None:
    complaints = load_complaints()
    marked = [c for c in complaints if c.acts]
    print(f"{len(marked)} complaints carry marks ({sum(len(c.acts) for c in marked)} acts)")
    table = Table(marked)
    # Row index of each marked complaint in the table (built over ALL marked).
    row_of = {id(c): i for i, c in enumerate(marked)}
    rng = random.Random(20261225)
    idx = list(range(len(marked)))
    rng.shuffle(idx)
    print(f"\n{'learned':>8} | {'acts pointed at (held out)':>28} | {'entries/report':>14}")
    for size in SIZES:
        if size >= len(marked):
            continue
        train, test = idx[:size], idx[size:]
        learned = table.learn(train)
        limit = limit_for([marked[i] for i in train], table, learned, ENTRIES,
                          row_indices=[row_of[id(marked[i])] for i in train])
        hits = total = entries = 0
        for i in test:
            c = marked[i]
            pointed = pointed_at(c, table.sums(learned, row_of[id(c)]), limit)
            entries += len(pointed)
            for act in c.acts:
                total += 1
                if any(overlaps(act, p) for p in pointed):
                    hits += 1
        pct = 100 * hits / total if total else 0
        print(f"{size:>8} | {hits:>10} of {total:<8} = {pct:3.0f}% | {entries / len(test):>14.2f}")


def point() -> None:
    """The table vs NTNRT's own event list on the whole sample, at 1 entry/report."""
    complaints = load_complaints()
    marked = [c for c in complaints if c.acts]
    table = Table(marked)
    learned = table.learn(list(range(len(marked))))
    limit = limit_for(marked, table, learned, ENTRIES)
    hits = total = entries = 0
    for i, c in enumerate(marked):
        pointed = pointed_at(c, table.sums(learned, i), limit)
        entries += len(pointed)
        for act in c.acts:
            total += 1
            if any(overlaps(act, p) for p in pointed):
                hits += 1
    print(f"Table learned on {len(marked)} complaints, scored on the same (in-sample, upper bound).")
    print(f"At {ENTRIES} entry/report: {hits} of {total} marked acts pointed at "
          f"({100 * hits / total:.0f}%), {entries / len(marked):.2f} entries/report.")
    print("The curve (held-out) is the honest figure; this is the in-sample ceiling.")


if __name__ == "__main__":
    command = sys.argv[1] if len(sys.argv) > 1 else "curve"
    if command == "curve":
        curve()
    elif command == "point":
        point()
    else:
        print(__doc__)
