"""
Search patterns, each compiled once.

The rules and passes hold far more patterns than the 512 that Python's own
cache keeps, so `re.search(pattern, text)` compiled the same ones for every
sentence. Use this for patterns from a fixed list, never for one built from a
narrative: nothing is ever dropped here.
"""

import re
from functools import lru_cache

compiled = lru_cache(maxsize=None)(re.compile)


def search(pattern: str, text: str, flags: int = 0) -> re.Match[str] | None:
    """`re.search`, without compiling the pattern again."""
    return compiled(pattern, flags).search(text)
