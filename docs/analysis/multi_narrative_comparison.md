# Multi-Narrative Comparison and Questions: analysis

| | |
|---|---|
| **Status** | Active |
| **Created** | 2026-12-24 |
| **Required by** | [`engine_milestone.md`](../milestones/engine_milestone.md) §5 ("No comparison of several reports … needs its own analysis document first"), [`PROJECT_GOVERNANCE_AND_PLANNING.md`](../PROJECT_GOVERNANCE_AND_PLANNING.md) §5 |
| **Bound by** | [`SCOPE_AND_ETHICS.md`](../SCOPE_AND_ETHICS.md) §2 |

## 1. Context and assumptions

V6 built two features inside NTNRT (`ntnrt/v6/questions.py`, `ntnrt/v6/comparison.py`).
Questions are already rendered into the report by the structured renderers.
Comparison is not reachable from any entry point: the CLI, the web page and the
Engine cannot compare two accounts. This document decides whether the Engine
should expose them, and how.

Assumptions:

- The caller (a person, or a program acting for one) holds the narratives. The
  Engine never collects, stores or retrieves them.
- The accounts are of the **same incident**, supplied together by the caller.
  Comparison is not a search across a corpus.
- "Neutral" applies to the comparison output too: findings restate what each
  account says, and decide nothing.

## 2. The ethical boundary

`SCOPE_AND_ETHICS.md` §2 forbids NTNRT to "aggregate narratives into profiles or
patterns", to "rank, score, or label individuals or institutions", and to
"perform fact-checking or verification".

Comparison sits close to these lines. It is allowed only when it stays a
**restatement tool**:

| Allowed | Forbidden |
|---|---|
| List what each source says, side by side | Build a profile of any person or institution |
| Flag that two accounts differ on a point | Say which account is true, or rank them |
| Count agreements and differences as facts about the accounts | Score, grade or label individuals |
| Name the points a human may want to clarify | Verify, fact-check, or infer intent/wrongdoing |

The comparison output is therefore a **reading aid for a human**, not a verdict
machine. It holds no truth claim. A "contradiction" finding means only: *these
two texts say different things* — not that anyone lied, and not that the tool
has established the facts.

## 3. Risks

**Technical**

- Similarity matching is lexical (`SequenceMatcher`), not semantic. It finds
  word overlap, not meaning. It will miss paraphrased agreements and can flag
  coincidental overlaps. Findings are therefore suggestions about *text*, never
  about *events*.
- Consistency score: a single number over findings invites misreading as a
  verdict. Mitigation: the Engine returns counts; the number is documented as a
  property of the *comparison run*, not of any person, and no output of it may
  be used to rank people.

**Legal / ethical**

- Comparison of official accounts (e.g. a complainant and a police report) can
  be used to attack one party. Mitigation: the output is neutral restatement;
  it attributes every statement to its source label; it recommends nothing.
- Aggregation creep: a caller could feed many narratives through the same
  Engine instance to build a pattern. Mitigation: none in code — the Engine is
  a local library; the boundary is contractual, like all of §2, and rests on
  the consumer. The Engine stores nothing, so there is nothing to aggregate
  here.

## 4. Trade-offs

- **Expose vs. keep internal.** The features exist, are tested, and the
  operator approved the roadmap item "B7: V6 into Engine". Keeping them
  internal leaves the work half-done. Expose, with the boundary above.
- **Engine method vs. web/CLI feature.** The Engine is the layer that owns
  "requests, options, result format". Comparison is a request. The web page and
  CLI consume it later; the Engine comes first.
- **Free function vs. Engine method.** A free function would bypass the run
  record and the per-request isolation. Engine methods keep both: a comparison
  is a run, with its own request id and record.

## 5. Why this is acceptable now

- No storage, no network, no accounts: the Engine stays a local library (§3 of
  SCOPE_AND_ETHICS).
- The output restates sources under their caller-given labels. It creates no
  new data about any person beyond what the caller supplied.
- The feature is opt-in per call; nothing changes for existing callers.

## 6. Conditions to revisit

Revisit (or withdraw) this design if any of these happens:

- A consumer starts storing comparison outputs across cases, or uses them to
  profile individuals — that is §2 territory and no longer NTNRT's concern,
  but the project should say so publicly.
- Semantic comparison replaces lexical matching: the finding wording must then
  be re-examined, because "the model says these contradict" is closer to
  verification than to restatement.
- Comparison outputs are ever attached to a legal or enforcement process:
  stop, and require a new document.

## 7. Failure modes

| Failure | Behaviour |
|---|---|
| Fewer than 2 sources | Refused with `COMPARE_NEEDS_TWO_SOURCES`. A comparison of one account is a report, not a comparison |
| A source report is refused (status != success/partial) | Refused with `COMPARE_SOURCE_REFUSED`. Nothing is built from a text that made no report |
| Zero findings (identical accounts) | A valid result: 0 findings, consistency 1.0. Not an error |
| Similarity misses a paraphrase | Expected. Findings are suggestions about text; the disclaimer is part of the output |

## 8. Testability

- Comparison of two identical accounts → 0 contradictions, consistency 1.0.
- Comparison of two clearly different accounts → unique claims / differences
  found, no crash.
- One source → refused, with the diagnostic code.
- Refused source → refused comparison.
- Labels are caller-given and come back unchanged (metadata rule).
- Questions: every report can ask for its questions; a report with a vague
  statement yields at least one question; the question set never contains the
  original identifiers beyond what the report itself holds.