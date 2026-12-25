"""
Find passages that may accuse somebody by adding up word weights.

The weights stand in ``data/accusation_weights.txt``, one per line, so each can be read
and corrected. They were learned once, from complaints an AI had marked
(``scripts/accusation_table.py``); nothing is learned here. A word gets the sum of the
weights for itself, its letter groups and its neighbours, and the words that added most
are given with every passage.

The table only points out what a person should look at. It changes no sentence.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

FILE = Path(__file__).parent / "data" / "accusation_weights.txt"
NEAR = 6  # How many words away a neighbour may stand

_WORD = re.compile(r"[A-Za-z]+(?:\s?'\s?[a-z]+)?|\{?\$[\d.,]+\}?|\d+|[.!?;,:()\"]")
_LITTLE = {"the", "a", "an", "to", "of", "and", "in", "on", "it", "is", "was", "i", "my", "me", "that", "this", "for", "with"}

_ENDS = {".", "!", "?"}

Word = tuple[int, int, str]


@dataclass(frozen=True)
class Passage:
    start: int
    end: int
    because: tuple[str, ...]  # The words that added most


@dataclass(frozen=True)
class Table:
    weights: dict[str, float]
    constant: float
    limit: float  # A word belongs to a passage from this sum on


def words_of(text: str) -> list[Word]:
    text = text.replace("’", "'")
    return [(m.start(), m.end(), re.sub(r"\s", "", m.group().lower())) for m in _WORD.finditer(text)]


def patterns(words: list[Word], k: int) -> dict[str, float]:
    """What the table can know about word `k`: itself, its letter groups and its neighbours."""
    return {pattern: value for pattern, value, _ in _patterns_with_places(words, k)}


def _patterns_with_places(words: list[Word], k: int) -> list[tuple[str, float, tuple[int, ...]]]:
    def at(j: int) -> str:
        return words[j][2] if 0 <= j < len(words) else "_"

    word = at(k)
    found: dict[str, tuple[float, tuple[int, ...]]] = {f"w={word}": (1, (k,))}
    framed = f"<{word}>"
    for n in (3, 4, 5):
        for i in range(len(framed) - n + 1):
            found[f"c={framed[i:i + n]}"] = (0.5, (k,))
    for d in (-3, -2, -1, 1, 2, 3):
        found[f"{d}={at(k + d)}"] = (1, (k + d,))
    for d in range(-NEAR, NEAR + 1):
        if d:
            found[f"near={at(k + d)}"] = (0.5, (k + d,))
    found[f"b={at(k - 1)} {word}"] = (1, (k - 1, k))
    found[f"b2={word} {at(k + 1)}"] = (1, (k, k + 1))
    found[f"t={at(k - 2)} {at(k - 1)} {word}"] = (1, (k - 2, k - 1, k))
    return [(pattern, value, places) for pattern, (value, places) in found.items()]


def join(words: list[Word], sums: list[float], limit: float) -> list[tuple[int, int]]:
    """Neighbouring words above the limit are one passage. Returns first and last word."""
    found: list[tuple[int, int]] = []
    for k, (start, _, word) in enumerate(words):
        if sums[k] < limit or not word[-1].isalnum():
            continue
        if found and found[-1][1] == k - 1 and start - words[k - 1][1] <= 2:
            found[-1] = (found[-1][0], k)
        else:
            found.append((k, k))
    return found


@lru_cache(maxsize=1)
def table() -> Table:
    weights: dict[str, float] = {}
    numbers: dict[str, float] = {}
    for line in FILE.read_text(encoding="utf-8").splitlines():
        if line and not line.startswith("#"):
            number, pattern = line.split("\t", 1)
            (weights if "=" in pattern else numbers)[pattern] = float(number)
    return Table(weights, numbers["constant"], numbers["limit"])


def sums_of(words: list[Word]) -> list[float]:
    """The sum for every word: what `patterns` gives, times the weights, without the detour."""
    known = table()
    get = known.weights.get
    plain = ["_"] * 3 + [word for _, _, word in words] + ["_"] * 3
    alone: dict[str, float] = {}  # Of the word itself, for words that come back
    close: dict[str, float] = {}
    for word in set(plain):
        framed = f"<{word}>"
        groups = {framed[i:i + n] for n in (3, 4, 5) for i in range(len(framed) - n + 1)}
        alone[word] = get(f"w={word}", 0.0) + sum(get(f"c={group}", 0.0) for group in groups) / 2
        close[word] = get(f"near={word}", 0.0) / 2
    sums = []
    for k in range(3, len(plain) - 3):
        word, before, after = plain[k], plain[k - 1], plain[k + 1]
        around = {*plain[max(3, k - NEAR):k], *plain[k + 1:min(k + 1 + NEAR, len(plain) - 3)]}
        if k - NEAR < 3 or k + NEAR >= len(plain) - 3:
            around.add("_")  # The text begins or ends here
        sums.append(
            known.constant + alone[word] + sum([close[w] for w in around])
            + get(f"-3={plain[k - 3]}", 0.0) + get(f"-2={plain[k - 2]}", 0.0) + get(f"-1={before}", 0.0)
            + get(f"1={after}", 0.0) + get(f"2={plain[k + 2]}", 0.0) + get(f"3={plain[k + 3]}", 0.0)
            + get(f"b={before} {word}", 0.0) + get(f"b2={word} {after}", 0.0)
            + get(f"t={plain[k - 2]} {before} {word}", 0.0)
        )
    return sums


def find_passages(text: str) -> list[Passage]:
    """Where the sums say that somebody may be accused, in order."""
    words = words_of(text)
    return [
        Passage(words[first][0], words[last][1], _strongest(words, first, last))
        for first, last in join(words, sums_of(words), table().limit)
    ]


def _strongest(words: list[Word], first: int, last: int) -> tuple[str, ...]:
    """Up to three words of the sentence that spoke most for the passage, in the order of the text."""
    begin, end = first, last
    while begin > 0 and words[begin - 1][2] not in _ENDS:
        begin -= 1
    while end + 1 < len(words) and words[end + 1][2] not in _ENDS:
        end += 1
    weights = table().weights
    share: dict[int, float] = {}
    for k in range(first, last + 1):
        for pattern, value, places in _patterns_with_places(words, k):
            for place in places:
                if begin <= place <= end and words[place][2] not in _LITTLE and words[place][2][-1].isalnum():
                    share[place] = share.get(place, 0.0) + weights.get(pattern, 0.0) * value / len(places)
    best = [place for place in sorted(share, key=lambda p: -share[p])[:3] if share[place] > 0]
    return tuple(dict.fromkeys(words[place][2] for place in sorted(best)))
