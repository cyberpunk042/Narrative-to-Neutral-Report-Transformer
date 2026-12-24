"""
Where the direct quotes are.

One definition for every step that must not edit someone's exact words. It
expects straight quotation marks, which is what p00 produces.
"""

from __future__ import annotations

import re

# Typographic marks, as phones and word processors type them. One character
# each, so character offsets do not move.
_STRAIGHT = str.maketrans({
    "\u201c": '"', "\u201d": '"', "\u201e": '"', "\u201f": '"',
    "\u2018": "'", "\u2019": "'", "\u201a": "'", "\u201b": "'",
})

_PARAGRAPH = re.compile(r"(?:(?!\n\n).)+", re.DOTALL)
_DOUBLE = re.compile(r'"([^"]*)"')
# A mark is missing somewhere: pair only marks that look like an opening and a
# closing one, or the text between two quotes would count as a quote.
_DOUBLE_UNBALANCED = re.compile(r'"(?=[^\s.,;:!?)])([^"]*)"(?!\w)')
# An apostrophe ("didn't", "Smith's", "the officers' car") does not open a quote.
_SINGLE = re.compile(r"(?<!\w)'(?=\S)((?:[^'\"]|(?<=\w)'(?=\w))*)(?<=\S)'(?!\w)")


def straighten_quotes(text: str) -> str:
    """Replace typographic quotation marks and apostrophes with straight ones."""
    return text.translate(_STRAIGHT)


def find_quotes(text: str) -> list[tuple[int, int]]:
    """Return the (start, end) of each quote's content, without its marks, in order."""
    spans: list[tuple[int, int]] = []
    for paragraph in _PARAGRAPH.finditer(text):
        offset, body = paragraph.start(), paragraph.group()
        pattern = _DOUBLE if body.count('"') % 2 == 0 else _DOUBLE_UNBALANCED
        double = [m.span(1) for m in pattern.finditer(body)]
        single = [
            m.span(1) for m in _SINGLE.finditer(body)
            if not any(start <= m.start() < end for start, end in double)
        ]
        spans += [(offset + s, offset + e) for s, e in double + single if e > s]
    return sorted(spans)
