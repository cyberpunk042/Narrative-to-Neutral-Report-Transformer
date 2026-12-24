"""Ids that are the same each time the same narrative is transformed."""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from uuid import uuid4

# The ids given so far in the report being made. Each report counts for itself.
_given: ContextVar[Counter[str] | None] = ContextVar("ntnrt_ids", default=None)


@contextmanager
def numbered_ids() -> Iterator[None]:
    """Inside this block, ``new_id`` counts from 1."""
    token = _given.set(Counter())
    try:
        yield
    finally:
        _given.reset(token)


def new_id(prefix: str) -> str:
    """``ent_0001``, ``ent_0002``, ... within one report. Outside of one, a random id."""
    given = _given.get()
    if given is None:
        return f"{prefix}_{uuid4().hex[:8]}"
    given[prefix] += 1
    return f"{prefix}_{given[prefix]:04d}"
