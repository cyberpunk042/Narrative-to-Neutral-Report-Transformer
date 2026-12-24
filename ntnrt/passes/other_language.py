"""
Sentences in another language: kept word for word, and not analyzed.

    p10_segment      set_aside     the analysis does not see them
    p70_render       put_back      each returns to its place, as a placeholder
    p80_package      write_out     the placeholder becomes the sentence

The placeholder stays until the end, because the clean-up passes know English only:
they would cut "brutal" out of a German sentence.
"""

from __future__ import annotations

from dataclasses import dataclass

from ntnrt.core.context import TransformContext
from ntnrt.ir.schema_v0_1 import Segment
from ntnrt.nlp.language import blank, find_foreign

CODE = "SENTENCE_NOT_ANALYZED"

_FIRST_PLACEHOLDER = 0xE000  # Private characters: no meaning, no upper or lower case
_LAST_PLACEHOLDER = 0xF8FF


@dataclass
class SetAside:
    """A sentence that waits outside the analysis."""

    text: str
    start: int
    end: int
    language: str
    placeholder: str

    @property
    def ending(self) -> str:
        """Its punctuation stays visible: the next sentence depends on it."""
        return self.text[len(self.text.rstrip(".!?。！？؟")) :]


def set_aside(ctx: TransformContext) -> str:
    """The narrative with spaces in place of these sentences."""
    text = ctx.normalized_text
    foreign = find_foreign(text)
    if not foreign:
        return text
    unused = (chr(c) for c in range(_FIRST_PLACEHOLDER, _LAST_PLACEHOLDER) if chr(c) not in text)
    ctx.set_aside = [
        SetAside(text[f.start : f.end], f.start, f.end, f.language, placeholder)
        for f, placeholder in zip(foreign, unused, strict=False)
    ]
    languages = ", ".join(dict.fromkeys(f.language for f in foreign))
    ctx.add_diagnostic(
        level="warning",
        code=CODE,
        message=f"Sentences in another language were kept word for word and not analyzed: {len(foreign)} ({languages})",
        source="p10_segment",
    )
    return blank(text, foreign)


def put_back(ctx: TransformContext) -> None:
    """Add the sentences to the segments, each in its place."""
    if not ctx.set_aside:
        return
    ctx.segments = sorted(
        [
            *ctx.segments,
            *(
                Segment(
                    id=f"other_{i:03d}", text=s.placeholder + s.ending,
                    start_char=s.start, end_char=s.end, source_line=None,
                )
                for i, s in enumerate(ctx.set_aside)
            ),
        ],
        key=lambda segment: segment.start_char,
    )
    chars = list(ctx.normalized_text)
    for s in ctx.set_aside:
        chars[s.start : s.end] = s.text
    ctx.normalized_text = "".join(chars)


def write_out(ctx: TransformContext) -> None:
    """Put the sentences themselves in place of the placeholders."""
    if not ctx.set_aside:
        return
    words = str.maketrans({s.placeholder: s.text[: len(s.text) - len(s.ending)] for s in ctx.set_aside})
    ctx.rendered_text = ctx.rendered_text.translate(words) if ctx.rendered_text else ctx.rendered_text
    for section in ctx.sections:
        for item in section.items:
            item.text = item.text.translate(words)
    for segment in ctx.segments:
        segment.text = segment.text.translate(words)
        if segment.neutral_text:
            segment.neutral_text = segment.neutral_text.translate(words)
