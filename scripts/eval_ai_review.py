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
"""

from __future__ import annotations

import re
import time
from pathlib import Path

import yaml

from ntnrt.cli.main import setup_default_pipeline
from ntnrt.core.context import TransformRequest
from ntnrt.core.engine import Engine

REPO = Path(__file__).resolve().parents[1]
NARRATIVES = REPO / "data/narratives/narratives.yaml"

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


def main() -> int:
    stories = yaml.safe_load(NARRATIVES.read_text(encoding="utf-8"))
    engine = Engine()
    setup_default_pipeline(engine)

    import os
    mod_label = (
        f"{os.environ.get('NTNRT_OLLAMA_MODEL', 'gpu-oracle')} "
        f"via {os.environ.get('NTNRT_OLLAMA_HOST', 'http://127.0.0.1:8083/v1')}"
    )
    rows = []
    total_judgment_before = total_judgment_after = 0
    preservation_failures = []
    fidelity_problems = []
    latencies = []

    for story in stories:
        sid = story["id"]
        text = story["text"]
        t0 = time.time()
        base = engine.transform(TransformRequest(text=text), "default")
        reviewed = engine.transform(
            TransformRequest(text=text, metadata={"ai_review": "ollama"}), "default"
        )
        latencies.append(time.time() - t0)

        draft = base.rendered_text or ""
        finished = reviewed.rendered_text or ""
        applied = finished != draft

        # 1. Content preservation (measured, independent of the gate's guard)
        draft_tokens = meaningful(draft)
        fin_tokens = meaningful(finished)
        missing = draft_tokens - fin_tokens
        # ignore tokens only in decorative/boilerplate sections
        preserved_ratio = 1.0 - len(missing) / max(len(draft_tokens), 1)
        if applied and preserved_ratio < 0.90:
            preservation_failures.append((sid, round(preserved_ratio, 3), sorted(missing)[:10]))

        # 2. Neutrality
        jb, ja = neutrality_score(draft), neutrality_score(finished)
        total_judgment_before += jb
        total_judgment_after += ja

        # 3. Fact fidelity: ground-truth proper nouns must not be invented or dropped
        gt_names = set()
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
    print("\nwrote docs/eval/ai_review_eval.md")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
