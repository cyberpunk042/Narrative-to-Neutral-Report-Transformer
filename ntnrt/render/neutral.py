"""
The neutral wording of a sentence, or of a part of it.

A report shows a clause either in the wording of the narrative or as the
reporter's exact words in quotation marks, so that no section repeats an
accusation as the report's own.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Iterable
from typing import TYPE_CHECKING

from ntnrt.render.verbatim import mask_verbatim, unmask_verbatim

if TYPE_CHECKING:
    from ntnrt.ir.schema_v0_1 import Segment

_HEDGE = re.compile(r"\b(alleged(?:ly)?) ?$", re.IGNORECASE)
_NEXT_WORD = re.compile(r"\s*([\w'’-]+)")


def quoted(words: str) -> str:
    """The reporter's exact words, marked as such."""
    return f"“{words}”" if '"' in words else f'"{words}"'


def in_neutral_words(clause: str, segment: Segment) -> str:
    """
    A clause of the segment, with the changes the narrative makes to it.

    If a change reaches beyond the clause, the whole neutral sentence is returned.
    """
    start = segment.text.find(clause)
    if start < 0:
        raise ValueError("The clause is not in this segment")
    end = start + len(clause)
    changes = [
        t for t in segment.transforms
        if t.start_offset < end and (t.end_offset > start or t.start_offset == t.end_offset == start)
    ]
    if not changes:
        return clause
    if any(t.start_offset < start or t.end_offset > end for t in changes):
        return segment.neutral_text or segment.text
    text = segment.text
    for change in sorted(changes, key=lambda t: (t.start_offset, t.end_offset), reverse=True):
        text = text[: change.start_offset] + change.replacement_text + text[change.end_offset :]
        end += len(change.replacement_text) - (change.end_offset - change.start_offset)
    neutral = clean_text(text[start:end], continues=True)
    return neutral[:1].upper() + neutral[1:] if clause[:1].isupper() else neutral


def hedged_words(segments: Iterable[Segment]) -> dict[tuple[str, int], str]:
    """
    The words that the narrative marks, as (word, how often it was used so far): "alleged" or "allegedly".

    Counting instead of positions, because the text is read with small corrections.
    """
    used: Counter[str] = Counter()
    hedges = {}
    for segment in segments:
        marks = {}
        for change in segment.transforms:
            hedge = _HEDGE.search(change.replacement_text or "")
            word = _NEXT_WORD.match(segment.text, change.end_offset)
            if hedge and word:
                marks[word.start(1)] = hedge[1].lower()
        for word in re.finditer(r"[\w'’-]+", segment.text):
            key = word[0].lower()
            if word.start() in marks:
                hedges[key, used[key]] = marks[word.start()]
            used[key] += 1
    return hedges


def is_finished(text: str) -> bool:
    return not text or text.rstrip("\"'”’)").endswith((".", "!", "?"))


def with_hedges(sentence: str, segments: Iterable[Segment]) -> str:
    """A sentence made from these segments, with the words marked that the narrative marks."""
    for (word, _), hedge in hedged_words(segments).items():
        sentence = re.sub(
            rf"\b(an? )?(?<!alleged )(?<!allegedly )({re.escape(word)})(?![\w'’-])",
            lambda m, hedge=hedge: f"{'an ' if m[1] else ''}{hedge} {m[2]}",  # type: ignore[misc]
            sentence, count=1, flags=re.IGNORECASE,
        )
    return sentence


def clean_text(text: str, *, continues: bool = False, changed: bool = True) -> str:
    """
    Clean up artifacts from transformations.

    V5: Enhanced grammar fixes for common neutralization artifacts.
    A sentence that no rule changed stays as written, except for a missing period.
    """
    if not changed:
        result = text.strip()
        return result if continues or is_finished(result) else result + "."

    result, quotes = mask_verbatim(text)

    # Remove double spaces
    while "  " in result:
        result = result.replace("  ", " ")

    # Remove orphaned punctuation
    result = result.replace(" .", ".").replace(" ,", ",")
    result = re.sub(r"(?<!\.)\.\.(?!\.)", ".", result).replace(",,", ",")  # not "..."

    # V5: Fix sentence start artifacts
    result = result.replace("He  ", "He ").replace("She  ", "She ")
    result = result.replace("They  ", "They ").replace("I  ", "I ")

    # V5: Fix common pronoun/article issues
    result = result.replace(" a a ", " a ")
    result = result.replace(" an an ", " an ")
    result = result.replace(" the the ", " the ")

    # V5: Fix dangling connectors
    result = result.replace(", and,", " and")
    result = result.replace(", but,", " but")
    result = result.replace(", or,", " or")

    # V5: Fix leading punctuation on sentences
    while result.startswith(", ") or result.startswith(". "):
        result = result[2:]

    # Trim
    result = unmask_verbatim(result, quotes).strip()

    # Ensure proper sentence ending (which may sit inside a closing quote)
    if not continues and not is_finished(result):
        result += "."

    return result

