"""
Can a table of word weights point at the acts that NTNRT does not list, and does it get
better with more narratives?

See docs/milestones/events_milestone.md, step 2. ARCHIVE is the complaints file that
scripts/two_judges.py reads. AVIATION is a folder with the report sets of
https://asrs.arc.nasa.gov/search/reportsets.html, made into text with `pdftotext`.
"curve" needs scikit-learn. The narratives themselves never enter the repository.

    python scripts/event_table.py draw ARCHIVE.zip AVIATION ALREADY_READ.txt
    python scripts/event_table.py parts ARCHIVE.zip AVIATION FOLDER
    python scripts/event_table.py collect ARCHIVE.zip AVIATION marks.txt
    python scripts/event_table.py curve ARCHIVE.zip AVIATION
    python scripts/event_table.py why ARCHIVE.zip AVIATION       the same, measured by the readers' marks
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
from accusation_table import AT_LEAST, GROUPS  # noqa: E402

FIRST = two_judges.FOLDER / "events_first.json"  # The acts of the four samples, and what NTNRT 0.5.0 did with them
SAMPLE = two_judges.FOLDER / "events_learn.json"
MARKS = two_judges.FOLDER / "events_learn_marks.json"
SEED = 20261225
BANK, AIR = 720, 240
FOLDS = 5
DIVISIONS = (1, 2, 3)  # The four samples are divided three times; the mean counts
LENGTHS = (0.5, 1.0, 1.5, 2.0)  # Entries per report. 1.0 decides
SIZES = (0, 120, 240, 480, 720, 960)  # New narratives, on top of the four samples


# ---------------------------------------------------------------- the texts

def read_aviation(folder: Path) -> dict[str, str]:
    """Report number -> what the first reporter wrote, for reports of usual length in the first person."""
    texts = {}
    whole = re.compile(r"ACN: (\d+).*?\nNarrative: 1\s*\n(.*?)\n(?=Narrative: 2|Synopsis|Callback)", re.S)
    for file in sorted(folder.glob("*.txt")):
        for number, text in whole.findall(file.read_text(encoding="utf-8", errors="replace")):
            text = "\n".join(line.strip() for line in text.replace("\f", "").splitlines())
            text = re.sub(r"(?<!\n)\n(?!\n)", " ", text).strip()
            if 60 <= len(text.split()) <= 450 and re.search(r"\b[Ii]\b", text):
                texts[f"asrs-{number}"] = text
    return texts


def draw(texts: dict[str, str], already_read: Path) -> None:
    known = set(already_read.read_text(encoding="utf-8").split())
    chooser = random.Random(SEED)
    unread = sorted(set(texts) - known)
    air = [n for n in unread if n.startswith("asrs-")]
    numbers = chooser.sample([n for n in unread if not n.startswith("asrs-")], BANK) + chooser.sample(air, AIR)
    chooser.shuffle(numbers)
    SAMPLE.write_text(json.dumps({
        "seed": SEED, "eligible": len(texts), "left_out_as_read_before": len(known & set(texts)),
        "sha256": two_judges.fingerprint([texts[n] for n in numbers]), "complaints": numbers,
    }, indent=1) + "\n", encoding="utf-8")
    print(f"{len(numbers)} of {len(unread)} unread narratives ({len(air)} about aviation)")


# ---------------------------------------------------------------- what the table sees

@dataclass
class Verb:
    seen: dict[str, float]
    act: bool  # Somebody marked it
    missing: bool  # ... and NTNRT lists it nowhere
    open: bool  # The table may point at it: NTNRT does not list it


@dataclass
class Narrative:
    number: str
    verbs: list[Verb]
    unreachable: int = 0  # Missing acts that no verb tells. They count as not found


def patterns(sentence: list[Any], k: int) -> dict[str, float]:
    """The verb, its neighbours and its grammar, all of which NTNRT has worked out already."""
    verb = sentence[k]
    children = [
        f"{c.dep_}={c.lower_ if c.pos_ in {'PRON', 'AUX', 'PART', 'SCONJ', 'ADP'} else c.pos_}" for c in verb.children
    ]
    seen = dict.fromkeys((
        f"w={verb.lower_}", f"l={verb.lemma_.lower()}", f"tag={verb.tag_}", f"dep={verb.dep_}",
        f"h={verb.head.lemma_.lower()}", f"hp={verb.head.pos_}", f"dt={verb.dep_}{verb.tag_}",
        *(f"c={c}" for c in children), *(f"ct={c}{verb.tag_}" for c in children),
    ), 1.0)
    for step in (-3, -2, -1, 1, 2):
        if 0 <= k + step < len(sentence):
            seen[f"n{step}={sentence[k + step].lower_}"] = 1.0
            seen[f"p{step}={sentence[k + step].pos_}"] = 1.0
    seen["subject"] = float(any(c.startswith("nsubj") for c in children))
    before = {t.lower_ for t in sentence[max(0, k - 5) : k]}
    seen["maybe"] = float(bool(before & {"if", "would", "will", "should", "could", "can"}))
    seen["question"] = float(any("?" in t.text for t in sentence))
    return seen


def _words(text: str) -> list[str]:
    return re.sub(r"[^a-z0-9$]+", " ", text.lower()).split()


def read(number: str, text: str, acts: list[tuple[int, int, str]]) -> Narrative:
    """`acts`: the place of each marked verb and what NTNRT did with it, or "" if nobody checked that by hand."""
    from factualreport import Engine
    from ntnrt.nlp.spacy_loader import get_nlp

    report = Engine().run(text)
    listed = [
        set(_words(item.text)) for section in report.data.sections
        if section.id in {"observed_events", "follow_up_events", "unclear_events"} for item in section.items
    ]
    # NTNRT tidies spaces and quotation marks, so only letters and digits are compared
    places = [i for i, c in enumerate(text) if c.isalnum()]
    letters = "".join(text[i] for i in places)
    verbs, reached, at = [], set(), 0
    for segment in report.result.segments:
        own = "".join(c for c in segment.text if c.isalnum())
        start = letters.find(own, at)
        if start < 0:
            raise SystemExit(f"{number}: a sentence of the result is not in the text.")
        at = start + len(own)
        sentence = list(get_nlp()(segment.text))
        words = set(_words(segment.text))
        for k, token in enumerate(sentence):
            if token.pos_ != "VERB" or not any(c.isalnum() for c in token.text):
                continue
            first = places[start + sum(c.isalnum() for c in segment.text[: token.idx])]
            did = next((act for act in acts if act[0] <= first < act[1]), None)
            if did:
                reached.add(did)
            told = any(
                {token.lower_, token.lemma_.lower()} & event and len(event & words) >= len(event) / 2 for event in listed
            )
            missing = did[2] == "missing" if did and did[2] else not told
            verbs.append(Verb(patterns(sentence, k), did is not None, did is not None and missing, missing))
    return Narrative(number, verbs, sum(act[2] == "missing" and act not in reached for act in acts))


# ---------------------------------------------------------------- the curve

_JUDGED: list[Narrative] = []
_MORE: list[Narrative] = []


def load(texts: dict[str, str]) -> None:
    first = json.loads(FIRST.read_text(encoding="utf-8"))["narratives"]
    jobs = [(n, texts[n], [(a, b, did) for a, b, did in acts]) for n, acts in first.items()]
    judged = len(jobs)
    if MARKS.exists():
        drawn = json.loads(SAMPLE.read_text(encoding="utf-8"))["complaints"]
        own = [texts[n] for n in drawn]
        _, found = two_judges.marks(MARKS, own)
        jobs += [(n, t, [(a, b, "") for a, b in acts]) for n, t, acts in zip(drawn, own, found, strict=True)]
    with ProcessPoolExecutor(4) as pool:
        read_all = list(pool.map(read, *zip(*jobs, strict=True), chunksize=8))
    _JUDGED.extend(read_all[:judged])
    _MORE.extend(read_all[judged:])


def _names(narratives: list[Narrative]) -> set[str]:
    """Words that the grammar mostly takes for names."""
    every: Counter[str] = Counter()
    name: Counter[str] = Counter()
    for narrative in narratives:
        for verb in narrative.verbs:
            for step in (-3, -2, -1, 1, 2):
                word = next((p.split("=", 1)[1] for p in verb.seen if p.startswith(f"n{step}=")), None)
                if word:
                    every[word] += 1
                    name[word] += f"p{step}=PROPN" in verb.seen
    return {word for word, n in every.items() if name[word] / n > 0.5}


def sums_of(size: int, division: int, as_built: bool) -> list[list[float]]:
    """
    Every verb of the four samples, scored by a table made from other narratives, `size` of them new.

    as_built: without names, words for groups of people, and patterns of fewer than three narratives.
    """
    import numpy as np
    from sklearn.feature_extraction import DictVectorizer
    from sklearn.linear_model import LogisticRegression

    order = list(range(len(_JUDGED)))
    random.Random(division).shuffle(order)
    more = random.Random(division).sample(_MORE, size)
    sums: list[list[float]] = [[] for _ in _JUDGED]
    for fold in range(FOLDS):
        tested = order[fold::FOLDS]
        lessons = [_JUDGED[i] for i in order if i not in set(tested)] + more
        kept = None
        if as_built:
            stands_in = Counter(p for n in lessons for p in {p for v in n.verbs for p in v.seen})
            never = _names(lessons) | GROUPS
            kept = {p for p, n in stands_in.items() if n >= AT_LEAST and p.rpartition("=")[2] not in never}
        verbs = [v for n in lessons for v in n.verbs]
        reader = DictVectorizer(dtype=np.float32)
        rows = reader.fit_transform([v.seen if kept is None else {p: x for p, x in v.seen.items() if p in kept} for v in verbs])
        model = LogisticRegression(C=0.3, max_iter=400).fit(rows, [v.act for v in verbs])
        for i in tested:
            if _JUDGED[i].verbs:
                sums[i] = model.decision_function(reader.transform([v.seen for v in _JUDGED[i].verbs])).tolist()
    return sums


def score(sums: list[list[float]], length: float, only: str = "") -> tuple[float, float]:
    """The missing acts found, and the entries that are useful, if a report has `length` entries on average."""
    entries = sorted((
        (-total, verb.missing, narrative.number) for narrative, totals in zip(_JUDGED, sums, strict=True)
        for verb, total in zip(narrative.verbs, totals, strict=True) if verb.open
    ), key=lambda entry: entry[0])[: int(length * len(_JUDGED))]
    entries = [e for e in entries if e[2].startswith(only)]
    judged = [n for n in _JUDGED if n.number.startswith(only)]
    missing = sum(n.unreachable + sum(v.missing for v in n.verbs) for n in judged)
    hits = sum(e[1] for e in entries)
    return hits / missing, hits / max(1, len(entries))


def curve() -> None:
    sizes = [s for s in SIZES if s <= len(_MORE)]
    jobs = [(s, d, False) for s in sizes[::-1] for d in DIVISIONS] + [(sizes[-1], d, True) for d in DIVISIONS]
    # Copies of this process, because they need the loaded narratives
    with ProcessPoolExecutor(4, mp_context=multiprocessing.get_context("fork")) as pool:
        results = dict(zip(jobs, pool.map(sums_of, *zip(*jobs, strict=True)), strict=True))

    def show(name: str, size: int, as_built: bool, length: float, only: str = "") -> None:
        runs = [score(results[size, d, as_built], length, only) for d in DIVISIONS]
        found, useful = (sum(run[k] for run in runs) / len(runs) for k in (0, 1))
        each = ", ".join(f"{run[0]:.1%}" for run in runs)
        print(f"{name:34} entries {length:.1f}   found {found:.1%} ({each})   useful {useful:.1%}")

    for size in sizes:
        for length in LENGTHS:
            show(f"{size} new narratives", size, False, length)
    for length in LENGTHS:
        show("... as it would be built", sizes[-1], True, length)
    show("... bank complaints", sizes[-1], False, 1.0, "cfpb-")
    show("... aviation reports", sizes[-1], False, 1.0, "asrs-")


def why() -> None:
    """
    How many unlisted acts do the readers see, and does the table find those?

    Asked after the result of "curve" was known. It explains that result and changes nothing about it.
    """
    global _JUDGED, _MORE
    old, new = _JUDGED, _MORE
    for name, group in (("four samples, old lists", old), ("new narratives, the readers", new)):
        acts = sum(v.act for n in group for v in n.verbs)
        missing = sum(n.unreachable + sum(v.missing for v in n.verbs) for n in group)
        print(f"{name:30} acts per report {acts / len(group):.1f}   not listed {missing / len(group):.2f}   "
              f"found by a perfect table with 1 entry per report at most {min(1.0, len(group) / missing):.0%}")
    _JUDGED, _MORE = new, []
    sums = sums_of(0, DIVISIONS[0], False)
    for length in (*LENGTHS, 3.0):
        found, useful = score(sums, length)
        print(f"readers' marks, entries {length:.1f}   found {found:.1%}   useful {useful:.1%}")


def main(command: str, archive: Path, aviation: Path, *rest: str) -> None:
    texts = {f"cfpb-{n}": t for n, t in two_judges.read_archive(archive).items()} | read_aviation(aviation)
    # The helpers of two_judges.py, for this sample
    two_judges.SAMPLE = SAMPLE
    two_judges.RULES = two_judges.FOLDER / "events_learn_instruction.html"
    two_judges.read_archive = lambda _: texts
    if command == "draw":
        draw(texts, Path(rest[0]))
    elif command == "parts":
        two_judges.write_parts(archive, Path(rest[0]))
    elif command == "collect":
        two_judges.collect(archive, Path(rest[0]), MARKS)
    elif command in {"curve", "why"}:
        load(texts)
        acts = sum(v.act for n in _MORE for v in n.verbs)
        print(f"{len(_JUDGED)} narratives of the four samples, {len(_MORE)} new ones with {acts} verbs that tell of an act\n")
        curve() if command == "curve" else why()
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    if len(sys.argv) < 4:
        raise SystemExit(__doc__)
    main(sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3]), *sys.argv[4:])
