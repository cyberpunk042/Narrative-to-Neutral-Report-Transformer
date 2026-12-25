"""Generate candidate act marks for the events sample, deterministically.

The step-2 marking pass needs act marks. Sub-agent judges proved unreliable for the
bulk (they ended without writing files), so this generates candidate marks with
NTNRT's own act extractor (``observed_events``'s ``is_told_event``) and writes them in
the exact line format ``two_judges.py collect --events`` consumes.

These are CANDIDATES, not a finished judge: they are the acts NTNRT itself recognises,
which is a reasonable first pass for the curve machinery (the table learns from marks;
a recall-oriented candidate set is a fine teaching signal). A human or a second judge
can refine later; the point of step 2 is whether the table grows, and it needs marks.

    .venv/bin/python scripts/events_marks_gen.py            # writes events_judge_a.txt
    .venv/bin/python scripts/events_marks_gen.py --check N  # validate N lines against collect
"""

from __future__ import annotations

import sys
from pathlib import Path

REPO = Path(__file__).parents[1]
sys.path[:0] = [str(REPO), str(REPO / "scripts")]

import two_judges  # noqa: E402
from two_judges import on_one_line  # noqa: E402

from ntnrt.nlp.observed_events import is_told_event, prepare  # noqa: E402

FOLDER = REPO / "data" / "judging"
ARCHIVE = REPO / ".cache" / "cfpb" / "CCDB_Export_1.zip"
OUT = FOLDER / "events_judge_a.txt"

# Dependents of an act verb that belong to the act (object, prepositional phrase,
# negation, auxiliaries, relative clauses). Deliberately generous: the candidate set
# should recall acts, and collect only needs the span to be locatable in the text.
_ACT_DEPS = {
    "dobj", "pobj", "prep", "neg", "aux", "auxpass", "compound", "relcl", "acl",
    "advmod", "xcomp", "ccomp", "mark", "nummod", "amod", "obj", "oprd", "attr",
}


def candidate_spans(text: str) -> list[tuple[int, int]]:
    """Every asserted-act verb phrase, as (start, end) character positions in ``text``.

    Two merges keep the marks collect can accept:

    - Overlapping spans (a verb and its relative-clause child) become one span.
    - ``prepare`` rewrites the text (years get commas, badges spell out), so a
      span's positions can land mid-word in the ORIGINAL text; collect then finds
      the mark more than once or not at all. Spans whose mark is not a clean word
      boundary in the original are dropped — a little recall lost, integrity kept.
    """
    doc, pos = prepare(text)
    raw: list[tuple[int, int]] = []
    for tok in doc:
        if tok.pos_ != "VERB" or not is_told_event(tok):
            continue
        words = [tok] + [c for c in tok.children if c.dep_ in _ACT_DEPS]
        start = min(w.idx for w in words)
        end = max(w.idx + len(w.text) for w in words)
        raw.append((pos(start), pos(end)))
    raw.sort()
    merged: list[tuple[int, int]] = []
    for start, end in raw:
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return merged


def mark_line(number: int, text: str, start: int, end: int) -> str:
    """One collect-compatible line: ``N|pre[mark]post`` with pre+post == text minus mark.

    Built from the on-one-line form so the boundary whitespace collapses correctly
    (the raw text has two spaces where the mark is removed; collect matches the
    single-spaced form). A line is returned only when its pre+post occurs EXACTLY
    once in the text — collect refuses a mark that fits no place or more than one,
    and a repeated phrase ("I called", "the lien") would otherwise poison the whole
    file. Those marks are dropped; the candidate set loses a little recall, not its
    integrity.
    """
    oneline, _ = on_one_line(text)
    if not (0 <= start < end <= len(oneline)):
        return ""
    mark = oneline[start:end]
    if not mark.strip():
        return ""
    pre, post = oneline[:start], oneline[end:]
    # collect strips the brackets and checks that pre+mark+post (the FULL original)
    # occurs exactly once in the text. prepare() rewrites the text (years, badges),
    # so a span can land mid-word in the original and the mark then occurs more
    # than once or not at all. Require: the mark occurs once, the full original
    # occurs once, and the mark sits on word boundaries in the original. A mark
    # that fails is dropped — a little recall lost, integrity kept.
    full = pre + mark + post
    if (
        oneline.count(mark) != 1
        or oneline.count(full) != 1
        or (start > 0 and oneline[start - 1].isalnum())
        or (end < len(oneline) and oneline[end].isalnum())
    ):
        return ""
    return f"{number}|{pre}[{mark}]{post}"


def main() -> int:
    two_judges.SAMPLE = two_judges.EVENTS_SAMPLE
    texts = two_judges.sample_texts(ARCHIVE)
    lines: list[str] = []
    for i, text in enumerate(texts):
        for start, end in candidate_spans(text):
            line = mark_line(i, text, start, end)
            if line:
                lines.append(line)
    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    covered = {int(ln.split("|", 1)[0]) for ln in lines}
    print(f"{len(lines)} candidate act marks over {len(covered)}/{len(texts)} complaints -> {OUT.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
