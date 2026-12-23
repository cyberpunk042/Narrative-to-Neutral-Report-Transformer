"""
Keep the narrator's own words out of reach of the text clean-up passes.

Some report sections promise Reporter's exact words. The passes that run after
rendering (p72 safety scrub, p75 punctuation) rewrite the whole report as text,
so those lines are swapped for placeholders while they run.
"""

from __future__ import annotations

DENIALS_HEADER = "DENIALS (as stated by Reporter)"
ORIGINAL_WORDING_HEADER = "ORIGINAL WORDING (Reporter's own words)"
_VERBATIM_HEADERS = {DENIALS_HEADER, ORIGINAL_WORDING_HEADER}

_PLACEHOLDER = "⟦{}⟧"


def mask_verbatim(text: str) -> tuple[str, list[str]]:
    """Swap the lines of verbatim sections for placeholders. Returns (text, lines)."""
    kept: list[str] = []
    lines = []
    in_verbatim = False

    for line in text.split("\n"):
        if line and not line.startswith((" ", "─", "ℹ️")):
            in_verbatim = line in _VERBATIM_HEADERS
        if in_verbatim and line.startswith(" "):
            content = line.lstrip()
            lines.append(line[: len(line) - len(content)] + _PLACEHOLDER.format(len(kept)))
            kept.append(content)
        else:
            lines.append(line)

    return "\n".join(lines), kept


def unmask_verbatim(text: str, kept: list[str]) -> str:
    """Put the lines taken out by ``mask_verbatim`` back."""
    for index, content in enumerate(kept):
        text = text.replace(_PLACEHOLDER.format(index), content, 1)
    return text
