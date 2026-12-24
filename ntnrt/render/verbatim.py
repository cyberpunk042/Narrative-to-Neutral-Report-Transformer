"""
Keep the narrator's own words out of reach of the text clean-up passes.

Quotes, and some whole report sections, promise someone's exact words. The passes
that run after rendering (p72 safety scrub, p75 punctuation) rewrite the whole
report as text, so those words are swapped for placeholders while they run.
"""

from __future__ import annotations

from collections.abc import Iterable

from ntnrt.nlp.quotes import find_quotes

DENIALS_HEADER = "DENIALS (as stated by Reporter)"
ORIGINAL_WORDING_HEADER = "ORIGINAL WORDING (Reporter's own words)"
TO_CHECK_HEADER = "PLEASE CHECK (may state a judgment as fact)"
EXCERPTS_HEADER = "NARRATIVE EXCERPTS (UNNORMALIZED)"
UNRESOLVED_HEADER = "EVENTS (ACTOR UNRESOLVED)"
RESERVATIONS_HEADER = "SAID WITH A RESERVATION"
SOURCE_DERIVED_HEADER = "SOURCE-DERIVED INFORMATION"
ADMINISTRATIVE_HEADER = "ADMINISTRATIVE ACTIONS"
_VERBATIM_HEADERS = {
    TO_CHECK_HEADER, DENIALS_HEADER, ORIGINAL_WORDING_HEADER, EXCERPTS_HEADER, UNRESOLVED_HEADER,
    RESERVATIONS_HEADER, SOURCE_DERIVED_HEADER, ADMINISTRATIVE_HEADER,
}

NARRATIVE_NOTE = "⚠️ This is machine-generated neutralization. Review for accuracy."

_PLACEHOLDER = "⟦{}⟧"


def mask_verbatim(text: str, untouched: Iterable[str] = ()) -> tuple[str, list[str]]:
    """
    Swap quotes and verbatim sections for placeholders. Returns (text, contents).

    Args:
        untouched: Sentences of the narrative that no rule changed, in order. They
            are kept exactly as written too.
    """
    kept: list[str] = []
    lines = []
    in_verbatim = False

    def hide(content: str) -> str:
        kept.append(content)
        return _PLACEHOLDER.format(len(kept) - 1)

    at = max(text.find(NARRATIVE_NOTE), 0)
    for sentence in filter(None, untouched):
        found = text.find(sentence, at)
        if found >= 0:
            placeholder = hide(sentence)
            text = text[:found] + placeholder + text[found + len(sentence):]
            at = found + len(placeholder)

    for line in text.split("\n"):
        if line and not line.startswith((" ", "─", "ℹ️")):
            in_verbatim = line in _VERBATIM_HEADERS
        if in_verbatim and line.startswith(" "):
            content = line.lstrip()
            lines.append(line[: len(line) - len(content)] + hide(content))
        else:
            # The marks stay, so punctuation around the quote can still be fixed
            pieces, last = [], 0
            for start, end in find_quotes(line):
                pieces += [line[last:start], hide(line[start:end])]
                last = end
            lines.append("".join([*pieces, line[last:]]))

    return "\n".join(lines), kept


def unmask_verbatim(text: str, kept: list[str]) -> str:
    """Put back what ``mask_verbatim`` took out."""
    for index, content in reversed(list(enumerate(kept))):
        text = text.replace(_PLACEHOLDER.format(index), content, 1)
    return text
