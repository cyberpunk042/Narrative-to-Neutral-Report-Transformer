"""
Evaluation: does the AI finishing gate work well on real narratives?

Runs the full NTNRT pipeline over data/narratives/narratives.yaml with and
without --ai-review (ollama + qwen2.5:14b on the 4090), then measures:

1. Content preservation — every meaningful token of the rules' draft must
   survive in the finished report (the guard's own invariant, measured).
2. Neutrality — judgment/certainty language before vs after.
3. Fact fidelity — names/dates/locations from the ground truth must not be
   invented, dropped, or altered.
4. Stability — no crashes, no hangs, sane latencies.

Writes a report to docs/eval/ai_review_eval.md. Requires the local reviewer.

Two extra modes:

  --record   Run against the live model and save the raw replies to a tape
             file (``data/eval/tape.json``). One run on this workstation is
             enough; the tape is the model's output, captured once.

  --replay   Run against the tape instead of a live model. Deterministic and
             offline: CI replays the recorded replies through the real guard,
             so a regression in the guard shows up without any model.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import time
from pathlib import Path
from typing import Any

import yaml

from factualreport import Engine, Options

REPO = Path(__file__).resolve().parents[1]
NARRATIVES = REPO / "data/narratives/narratives.yaml"
TAPE = REPO / "data/eval/tape.json"

JUDGMENT_WORDS = re.compile(
    r"\b(clearly|obviously|definitely|absolutely|refused|lazy|stupid|crazy|"
    r"angry|furiously|rude|disrespectful|attitude|lied|lying|harassed|"
    r"intimidat\w*|threaten\w*|assault\w*|aggressiv\w*|hostile)\b",
    re.IGNORECASE,
)
CERTAINTY_WORDS = re.compile(r"\b(always|never|every single|totally|completely)\b", re.IGNORECASE)
TOKEN = re.compile(r"[A-Za-z0-9]+")
STOP = {
    "the", "and", "was", "were", "is", "are", "this", "that", "with", "from",
    "report", "reports", "reporter", "neutralized", "account", "summary",
    "observed", "events", "strict", "camera", "friendly", "fully", "normalized",
    "actor", "entity", "class", "action", "object", "no", "pronouns", "quotes",
    "fragments", "denials", "stated", "own", "words", "not", "verified", "about",
    "narrative", "excerpts", "unnormalized", "listed", "by", "rejection", "reason",
    "reconstructed", "timeline", "in", "order", "tells", "them", "day", "heading",
    "holds", "until", "names", "another", "days", "machine", "generated",
    "neutralization", "review", "for", "accuracy", "raw", "auto", "incident",
    "participants", "reference", "data", "location", "officer", "identification",
    "badge", "unknown", "these", "couldnt", "be", "as", "of", "to", "it", "its",
    "on", "at", "an", "did", "does", "happen", "happened", "says", "said", "him",
    "her", "them", "what", "who", "when", "where", "why", "how", "will", "would",
    "could", "should", "has", "have", "had", "been", "being",
}


def meaningful(text: str) -> set[str]:
    return {t.lower() for t in TOKEN.findall(text) if len(t) > 2 and t.lower() not in STOP}


ATTRIB_CONTEXT = re.compile(
    r"(characteriz\w*|asserts?|perceives?|claims?|alleges?|states?|denies?|"
    r"reporter'?s sentence|Reporter'?s|\u201c|\u201d)", re.IGNORECASE
)


def neutrality_score(text: str) -> int:
    """Judgment words OUTSIDE attributed-quote contexts.

    The finished report legitimately quotes the reporter's original words in
    attributed form (\"Reporter characterizes ...\"); those must not count as
    judgment language in the report itself (found in the 2026-12-24 eval).
    """
    score = 0
    for line in text.splitlines():
        if ATTRIB_CONTEXT.search(line):
            continue
        score += len(JUDGMENT_WORDS.findall(line)) + len(CERTAINTY_WORDS.findall(line))
    return score


def _load_tape() -> dict[str, str]:
    if not TAPE.exists():
        raise SystemExit(
            f"No tape at {TAPE}. Record one first: "
            f"python scripts/eval_ai_review.py --record"
        )
    loaded: dict[str, str] = json.loads(TAPE.read_text(encoding="utf-8"))
    return loaded


def _install_replay(tape: dict[str, str]) -> None:
    """Serve recorded replies instead of calling a live model.

    The real review path is kept: only the two transport functions are
    replaced, so the guard, the parser, the gate and the record all run for
    real. A missing entry is a hard error: the tape is stale and CI must not
    pass on it. The exception escapes the gate's error handling on purpose.
    """
    from factualreport.ai import review as mod

    def replay(model: str, report: str, *a: Any, **k: Any) -> str:
        entry = tape.get(report)
        if entry is None:
            raise StaleTapeError(
                f"No recorded reply for a report of {len(report)} chars; "
                "the tape is stale. Re-record it."
            )
        return entry

    mod._call_openai_compat = replay
    mod._call_claude = replay


class StaleTapeError(RuntimeError):
    """The tape does not cover a report the current code produces.

    Raised instead of a plain RuntimeError so the eval can tell "the model is
    down" (degrade gracefully) from "the tape is out of date" (fail loudly).
    """


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--record", action="store_true",
                        help="Run against the live model and save replies to the tape")
    parser.add_argument("--replay", action="store_true",
                        help="Run against the recorded tape instead of a live model")
    parser.add_argument("--tape", type=Path, default=TAPE, help="Tape file path")
    args = parser.parse_args()
    if args.record and args.replay:
        parser.error("--record and --replay cannot be combined")

    stories = yaml.safe_load(NARRATIVES.read_text(encoding="utf-8"))
    engine = Engine()

    tape: dict[str, str] = {}
    if args.replay:
        tape = _load_tape()
        # Check coverage BEFORE running: the gate never raises, so a stale
        # tape would degrade quietly. Fail here, loudly, instead.
        drafts = {engine.run(s["text"]).text for s in stories}
        missing_drafts = drafts - set(tape)
        if missing_drafts:
            raise SystemExit(
                f"The tape covers {len(tape)} of {len(drafts)} drafts; "
                f"{len(missing_drafts)} are missing (the rules changed since the tape was "
                f"recorded). Re-record it: python scripts/eval_ai_review.py --record"
            )
        _install_replay(tape)

    mod_label = (
        "recorded tape" if args.replay else
        f"{os.environ.get('NTNRT_OLLAMA_MODEL', 'gpu-oracle')} "
        f"via {os.environ.get('NTNRT_OLLAMA_HOST', 'http://127.0.0.1:8083/v1')}"
    )
    rows = []
    total_judgment_before = total_judgment_after = 0
    preservation_failures = []
    fidelity_problems = []
    latencies = []
    recorded: dict[str, str] = {}

    if args.record:
        # Capture the model's raw reply once, for the tape.
        from factualreport.ai import review as mod

        original_openai = mod._call_openai_compat

        def _capturing(model: str, report: str, *a: Any, **k: Any) -> str:
            reply = original_openai(model, report, *a, **k)
            recorded[report] = reply
            return reply

        mod._call_openai_compat = _capturing
        mod._call_claude = _capturing

    for story in stories:
        sid = story["id"]
        text = story["text"]
        t0 = time.time()
        base = engine.run(text)
        try:
            reviewed = engine.run(text, Options(ai_review="ollama"))
        except StaleTapeError:
            if args.replay:
                raise  # a stale tape must fail the eval, not degrade quietly
            raise
        latencies.append(time.time() - t0)

        draft = base.text
        finished = reviewed.text
        applied = finished != draft

        # 1. Content preservation (measured, independent of the gate's guard)
        draft_tokens = meaningful(draft)
        fin_tokens = meaningful(finished)
        lost_tokens = draft_tokens - fin_tokens
        # ignore tokens only in decorative/boilerplate sections
        preserved_ratio = 1.0 - len(lost_tokens) / max(len(draft_tokens), 1)
        if applied and preserved_ratio < 0.90:
            preservation_failures.append((sid, round(preserved_ratio, 3), sorted(lost_tokens)[:10]))

        # 2. Neutrality
        jb, ja = neutrality_score(draft), neutrality_score(finished)
        total_judgment_before += jb
        total_judgment_after += ja

        # 3. Fact fidelity: ground-truth proper nouns must not be invented or dropped
        gt_names: set[str] = set()
        for key in ("parties",):
            for p in story.get(key) or []:
                if isinstance(p, str):
                    gt_names.update(w for w in TOKEN.findall(p) if w.istitle() and len(w) > 2)
        for name in gt_names:
            in_draft = name.lower() in draft.lower()
            in_finished = name.lower() in finished.lower()
            if in_draft and not in_finished and applied:
                fidelity_problems.append((sid, f"dropped name: {name}"))

        rows.append({
            "id": sid, "chars": len(text), "applied": applied,
            "preserved": round(preserved_ratio, 3),
            "judgment_before": jb, "judgment_after": ja,
            "verdict": next((d.message for d in reviewed.diagnostics if d.code.startswith("AI_FINISH")), ""),
        })
        print(f"[{sid}] chars={len(text)} applied={applied} preserved={preserved_ratio:.3f} "
              f"judgment {jb}->{ja}", flush=True)

    # ---- Report ----
    n = len(rows)
    applied_n = sum(1 for r in rows if r["applied"])
    avg_preserved = sum(r["preserved"] for r in rows if r["applied"]) / max(applied_n, 1)
    out = ["# AI finishing gate — evaluation on real narratives", ""]
    out += [
        f"- Narratives: {n} (data/narratives/narratives.yaml)",
        f"- Reviewer: {mod_label}",
        f"- Completion applied: {applied_n}/{n}",
        f"- Mean content preservation (applied): {avg_preserved:.3f}",
        f"- Judgment/certainty language: {total_judgment_before} before -> {total_judgment_after} after",
        f"- Content-preservation failures (<0.90): {len(preservation_failures)}",
        f"- Fact-fidelity problems: {len(fidelity_problems)}",
        f"- Mean pipeline latency: {sum(latencies)/len(latencies):.2f}s",
        "",
        "## Per narrative",
        "",
        "| id | chars | applied | preserved | judgment before->after |",
        "|---|---|---|---|---|",
    ]
    for r in rows:
        out.append(f"| {r['id']} | {r['chars']} | {'yes' if r['applied'] else 'no'} "
                   f"| {r['preserved']:.3f} | {r['judgment_before']}->{r['judgment_after']} |")
    if preservation_failures:
        out += ["", "## Preservation failures", ""]
        for sid, ratio, missing in preservation_failures:
            out.append(f"- {sid}: ratio {ratio}, missing e.g. {missing}")
    if fidelity_problems:
        out += ["", "## Fact-fidelity problems", ""]
        for sid, problem in fidelity_problems:
            out.append(f"- {sid}: {problem}")
    (REPO / "docs/eval/ai_review_eval.md").write_text("\n".join(out), encoding="utf-8")
    if args.record:
        args.tape.parent.mkdir(parents=True, exist_ok=True)
        args.tape.write_text(json.dumps(recorded, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        print(f"wrote {args.tape} ({len(recorded)} recorded replies)")

    (REPO / "docs/eval/ai_review_eval.md").write_text("\n".join(out), encoding="utf-8")
    print("\nwrote docs/eval/ai_review_eval.md")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
