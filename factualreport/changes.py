"""
Every word that differs between what was written and the neutral wording.

Found by comparing the two texts, not by asking the rules what they did: a later
step, or a rule that forgets to say so, cannot change a word unnoticed.
"""

from __future__ import annotations

import re
from difflib import SequenceMatcher
from typing import TYPE_CHECKING, NamedTuple

if TYPE_CHECKING:
    from collections.abc import Iterator, Sequence

    from ntnrt.ir.schema_v0_1 import Segment

_TOKEN = re.compile(r"\w(?:[\w'’-]*\w)?|--|[^\w\s]")
_WORD = re.compile(r"\w")


class WordChange(NamedTuple):
    """One place where the words differ. One of the first two can be empty, never both."""

    text: str
    replacement: str
    sentence: str


def find_changes(segments: Sequence[Segment], narrative: str) -> list[WordChange]:
    """Compare the sentences as written with the neutral ``narrative``, in order."""
    return [change for before, after in _side_by_side(segments, narrative) for change in _compare(before, after)]


def _side_by_side(segments: Sequence[Segment], narrative: str) -> Iterator[tuple[list[str], str]]:
    """
    Sentences, and what became of them.

    A step after the rules can change a sentence once more. It is then compared with
    all that stands before the next sentence that can be found.
    """
    waiting: list[str] = []
    at = 0
    for segment in segments:
        neutral = (segment.text if segment.neutral_text is None else segment.neutral_text).strip()
        found = narrative.find(neutral, at) if neutral else -1
        if found < 0 or (not waiting and narrative[at:found].strip()):
            waiting.append(segment.text)
            continue
        if waiting:
            yield waiting, narrative[at:found]
            waiting = []
        at = found + len(neutral)
        yield [segment.text], neutral
    if waiting or narrative[at:].strip():
        yield waiting, narrative[at:]


def _compare(sentences: list[str], after: str) -> Iterator[WordChange]:
    written = " ".join(sentences)
    ends = [len(" ".join(sentences[: number + 1])) for number in range(len(sentences))]
    before, now = list(_TOKEN.finditer(written)), list(_TOKEN.finditer(after))
    # The first word of a sentence can get a capital. That changes no word
    match = SequenceMatcher(None, [w[0].lower() for w in before], [w[0].lower() for w in now], autojunk=False)
    for kind, i, j, k, m in match.get_opcodes():
        text, replacement = _words(written, before[i:j]), _words(after, now[k:m])
        if kind != "equal" and _WORD.search(text + replacement):
            at = before[min(i, len(before) - 1)].start() if before else 0
            sentence = next((s for s, end in zip(sentences, ends, strict=True) if at < end), "")
            yield WordChange(text, replacement, " ".join(sentence.split()))


def _words(text: str, tokens: list[re.Match[str]]) -> str:
    return " ".join(text[tokens[0].start() : tokens[-1].end()].split()) if tokens else ""
