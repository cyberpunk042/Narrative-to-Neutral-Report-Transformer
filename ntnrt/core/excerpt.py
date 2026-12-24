"""The start of a text, to point the reader to a sentence."""

import re


def shorten(text: str, limit: int) -> str:
    """
    Cut at the end of a word, with "..." only if something is missing.

    In the middle of a word, a clean report could not turn a cut-off name into its label.
    """
    if len(text) <= limit:
        return text
    cut = text[:limit]
    if re.match(r"[\w'’-]", text[limit]):  # The last word goes on
        cut = re.sub(r"\S+\Z", "", cut)
    return cut.rstrip(" ,;:") + "..."
