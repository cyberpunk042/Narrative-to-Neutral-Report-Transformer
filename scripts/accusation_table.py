"""
Does a table of word weights find accusations, and does it get better with more complaints?

See docs/milestones/accusation_milestone.md. Needs scikit-learn, and the archive that
scripts/two_judges.py reads.

    python scripts/accusation_table.py curve ARCHIVE.zip      more complaints, better table?
    python scripts/accusation_table.py compare ARCHIVE.zip    replace the rules' list, or join it?
    python scripts/accusation_table.py write ARCHIVE.zip      ntnrt/nlp/data/accusation_weights.txt
    python scripts/accusation_table.py whole ARCHIVE.zip      NTNRT itself, on complaints its table never saw
"""

from __future__ import annotations

import json
import multiprocessing
import random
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

from ntnrt.nlp import doubtful  # noqa: E402
from ntnrt.nlp.accusation_table import FILE, Table, join, patterns, words_of  # noqa: E402

FOLDS = 5
DIVISIONS = (1, 2, 3)  # The complaints are divided three times; the mean counts
ENTRIES = 0.88  # Per report, rules and table together. The filters in doubtful.py leave about 0.8
SMALLEST = 0.03  # A weight nearer to zero is left out: it changes no result, and the file gets shorter
AT_LEAST = 3  # A pattern must stand in so many complaints
# Who somebody is may never count for or against them
GROUPS = set("""
    he him his himself she her hers herself man men woman women male males female females boy boys girl girls
    lady ladies gentleman gentlemen black white african asian hispanic latino latina mexican indian american
    chinese arab jewish muslim christian religion religious race racial foreign foreigner foreigners immigrant
    immigrants accent english spanish gay lesbian transgender old older elderly senior seniors young disabled
    disability veteran veterans poor homeless mother father wife husband son daughter
""".split())
LENGTHS = (0.4, 0.6, 0.8, 1.2)  # Entries per report
SIZES = (120, 240, 480, 960, 1440)  # And all there are



@dataclass
class Complaint:
    text: str
    first: list[Span]  # Marks of the first judge; none if only one judge read it
    teacher: list[Span]  # Marks of the second judge, or of the AI that only teaches
    marked: list[Span]  # What NTNRT marks as the reporter's claim
    listed: list[Span]  # What the rules of NTNRT list under PLEASE CHECK


# ---------------------------------------------------------------- the table

def names_in(texts: list[str]) -> set[str]:
    """
    Words that are written with a capital inside a sentence: banks, people, laws, "XXXX".

    The table may not learn that a certain company is often accused.
    """
    large: Counter[str] = Counter()
    every: Counter[str] = Counter()
    for text in texts:
        words = words_of(text)
        for before, (start, _, word) in zip(words, words[1:], strict=False):
            if word[0].isalpha() and before[2] not in {".", "!", "?", '"', ":"}:
                every[word] += 1
                large[word] += text[start].isupper()
    return {word for word, n in every.items() if large[word] / n > 0.6} - {"i", "i'm", "i've", "i'd", "i'll"}


def holds_name(pattern: str, names: set[str]) -> bool:
    kind, words = pattern.split("=", 1)
    return kind != "c" and any(word in names for word in words.split())


class Reader:
    """Every pattern of every complaint as numbers, read once for all tables."""

    def __init__(self, complaints: list[Complaint]) -> None:
        import numpy as np
        from scipy.sparse import csr_matrix, vstack

        self.left_out = names_in([c.text for c in complaints]) | GROUPS
        self.places: dict[str, int] = {}
        self.rows, self.answers, self.stands_in = [], [], []
        for complaint in complaints:
            words = words_of(complaint.text)
            values, columns, ends = [], [], [0]
            for k in range(len(words)):
                for pattern, value in patterns(words, k).items():
                    if not holds_name(pattern, self.left_out):
                        columns.append(self.places.setdefault(pattern, len(self.places)))
                        values.append(value)
                ends.append(len(columns))
            self.rows.append((np.array(values), np.array(columns, dtype=np.int32), np.array(ends, dtype=np.int32)))
            self.stands_in.append(np.unique(self.rows[-1][1]))
            self.answers.append(np.array([any(overlaps((w[0], w[1]), t) for t in complaint.teacher) for w in words], dtype=bool))
        width = len(self.places)
        self.rows = [csr_matrix(row, shape=(len(row[2]) - 1, width)) for row in self.rows]
        self._stack = vstack

    def learn(self, which: list[int]) -> tuple[Any, float]:
        """The weight of every pattern, and the constant."""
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
        added: list[float] = (self.rows[i] @ learned[0] + learned[1]).tolist()
        return added


def entries(complaint: Complaint, sums: list[float], limit: float, kept: list[Span] | None = None) -> list[Span]:
    """
    The passages under PLEASE CHECK: those of the rules that are `kept`, and the table's.

    What NTNRT marks in the sentence already, or the rules list, is not listed again.
    """
    words, kept = words_of(complaint.text), kept or []
    found = [(words[a][0], words[b][1]) for a, b in join(words, sums, limit)]
    return kept + [f for f in found if not any(overlaps(f, m) for m in complaint.marked + kept)]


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


def limit_for(complaints: list[Complaint], sums: list[list[float]], length: float, kept: list[list[Span]]) -> float:
    """The limit that gives `length` entries per report."""
    low, high = -15.0, 15.0
    for _ in range(18):
        middle = (low + high) / 2
        lists = [entries(c, s, middle, k) for c, s, k in zip(complaints, sums, kept, strict=True)]
        if sum(map(len, lists)) / len(complaints) > length:
            low = middle
        else:
            high = middle
    return high


# ---------------------------------------------------------------- the curve

_JUDGED: list[Complaint] = []
_MORE: list[Complaint] = []
_READER: list[Reader] = []


def _what_ntnrt_did(text: str) -> tuple[list[Span], list[Span]]:
    """By its rules alone: without the table."""
    from factualreport import Engine
    from ntnrt.passes import p70_render

    p70_render.find_passages = lambda text: []
    return two_judges.what_ntnrt_did(Engine(), text)


def sums_of(size: int, division: int) -> list[list[float]]:
    """Every judged complaint gets the sums of a table made from others, `size` of them."""
    chooser = random.Random(division)
    order = list(range(len(_JUDGED)))
    chooser.shuffle(order)
    sums: list[list[float]] = [[] for _ in _JUDGED]
    for fold in range(FOLDS):
        tested = order[fold::FOLDS]
        others = [i for i in order if i not in set(tested)] + [len(_JUDGED) + i for i in range(len(_MORE))]
        chooser.shuffle(others)
        learned = _READER[0].learn(others[:size])
        for i in tested:
            sums[i] = _READER[0].sums(learned, i)
    return sums


def _in_parallel(jobs: list[tuple[int, int]]) -> dict[tuple[int, int], list[list[float]]]:
    # Copies of this process, because they need the loaded complaints
    with ProcessPoolExecutor(3, mp_context=multiprocessing.get_context("fork")) as pool:
        return dict(zip(jobs, pool.map(sums_of, *zip(*jobs, strict=True)), strict=True))


def load(archive: Path, pool: ProcessPoolExecutor) -> None:
    folder, texts = two_judges.FOLDER, two_judges.read_archive(archive)
    for sample, first, second in (
        ("sample.json", "judge_a.json", "judge_b.json"),
        ("sample2.json", "judge_a2.json", "judge_b2.json"),
        ("learn.json", None, "learn_marks.json"),
        ("learn2.json", None, "learn2_marks.json"),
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


def mean(runs: list[dict[str, float]]) -> dict[str, float]:
    return {k: sum(r[k] for r in runs) / len(runs) for k in runs[0]}


def scored(sums: list[list[float]], length: float, kept: list[list[Span]]) -> dict[str, float]:
    limit = limit_for(_JUDGED, sums, length, kept)
    return score(_JUDGED, [entries(c, s, limit, k) for c, s, k in zip(_JUDGED, sums, kept, strict=True)])


def curve() -> None:
    """How the table gets better with more complaints. It replaces the rules' list here."""
    everything = len(_JUDGED) * (FOLDS - 1) // FOLDS + len(_MORE)
    sizes = [*(s for s in SIZES if s < everything), everything]
    results = _in_parallel([(size, division) for size in sizes[::-1] for division in DIVISIONS])
    nothing: list[list[Span]] = [[] for _ in _JUDGED]
    for size in sizes:
        for length in LENGTHS:
            show(f"learned from {size:4}", mean([scored(results[size, d], length, nothing) for d in DIVISIONS]))


def compare() -> None:
    """Shall the table replace the rules' list, or join it?"""
    from ntnrt.nlp.accusing_words import find_strong_words

    everything = len(_JUDGED) * (FOLDS - 1) // FOLDS + len(_MORE)
    results = _in_parallel([(everything, division) for division in DIVISIONS])
    strong = [
        [e for e in c.listed if any(overlaps(e, (a, b)) for a, b, _ in find_strong_words(c.text))] for c in _JUDGED
    ]
    ways = {"replace": [[] for _ in _JUDGED], "keep strong words": strong, "join": [c.listed for c in _JUDGED]}
    for name, kept in ways.items():
        for length in (0.6, 0.8, 1.0):
            show(name, mean([scored(s, length, kept) for s in results.values()]))


HEADER = """\
# How much each pattern speaks for (+) or against (-) "this may accuse somebody".
# Read by ntnrt/nlp/accusation_table.py. A wrong weight can be corrected here by hand.
#
# w=    the word itself              c=    a letter group of it; < and > are its ends
# -1=   the word before it           1=    the word after it, and so on up to 3
# near= a word at most 6 words away  b= b2= t=   with the word before, after, or two before
#
# Learned from {n} complaints to the Consumer Financial Protection Bureau (public domain),
# marked by an AI. Only patterns that stand in at least {least} of them, without names and
# without words for groups of people ("she", "elderly"). Made with
# scripts/accusation_table.py; the reasons are in docs/milestones/accusation_milestone.md.
"""


def write() -> None:
    """The table NTNRT uses, learned from everything. The limit comes from complaints it did not learn."""
    everything = len(_JUDGED) * (FOLDS - 1) // FOLDS + len(_MORE)
    results = _in_parallel([(everything, division) for division in DIVISIONS])
    rules = [c.listed for c in _JUDGED]
    limits = [limit_for(_JUDGED, sums, ENTRIES, rules) for sums in results.values()]
    print("limits:", limits)
    reader = _READER[0]
    weights, constant = reader.learn(list(range(len(reader.rows))))
    lines = sorted(f"{weights[place]:+.2f}\t{pattern}" for pattern, place in reader.places.items() if weights[place])
    lines.sort(key=lambda line: -float(line.split("\t")[0]))
    FILE.write_text(
        HEADER.format(n=len(reader.rows), least=AT_LEAST) + f"{constant:.2f}\tconstant\n{sum(limits) / len(limits):.2f}\tlimit\n"
        + "\n".join(lines) + "\n", encoding="utf-8")
    print(f"{FILE}: {len(lines)} weights, {FILE.stat().st_size // 1024} KB")


_FILTER = doubtful._accuses_nobody


def _whole(fold: int, filtered: bool) -> dict[int, tuple[list[Span], list[Span]]]:
    from factualreport import Engine
    from ntnrt.nlp import accusation_table

    order = list(range(len(_JUDGED)))
    random.Random(DIVISIONS[0]).shuffle(order)
    tested = order[fold::FOLDS]
    others = [i for i in range(len(_JUDGED) + len(_MORE)) if i not in set(tested)]
    weights, constant = _READER[0].learn(others)
    own = {pattern: float(weights[place]) for pattern, place in _READER[0].places.items() if weights[place]}
    made = Table(own, constant, accusation_table.table().limit)
    accusation_table.table = lambda: made  # type: ignore[assignment]
    doubtful._accuses_nobody = _FILTER if filtered else lambda token: False
    engine = Engine()
    return {i: two_judges.what_ntnrt_did(engine, _JUDGED[i].text) for i in tested}


def whole() -> None:
    """The finished program, with the limit of the finished table."""
    jobs = [(fold, filtered) for filtered in (True, False) for fold in range(FOLDS)]
    with ProcessPoolExecutor(3, mp_context=multiprocessing.get_context("fork")) as pool:
        done = list(pool.map(_whole, *zip(*jobs, strict=True)))
    for name, parts in (("with the filters of the rules", done[:FOLDS]), ("without them", done[FOLDS:])):
        did = {i: d for part in parts for i, d in part.items()}
        now = [Complaint(c.text, c.first, c.teacher, *did[i]) for i, c in enumerate(_JUDGED)]
        show(name, score(now, [c.listed for c in now]))


def main(command: str, archive: Path) -> None:
    with ProcessPoolExecutor(4) as pool:
        load(archive, pool)
    print(f"{len(_JUDGED)} judged complaints, {len(_MORE)} more to learn from\n")
    show("the rules alone", score(_JUDGED, [c.listed for c in _JUDGED]))
    _READER.append(Reader(_JUDGED + _MORE))
    {"curve": curve, "compare": compare, "write": write, "whole": whole}[command]()


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] not in {"curve", "compare", "write", "whole"}:
        raise SystemExit(__doc__)
    main(sys.argv[1], Path(sys.argv[2]))
