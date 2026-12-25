# SDD-002 — Alias and coreference resolution: track the person, not the string

> Status: **draft — awaiting operator approval** (design-first; no code until approved)
> Owner: agent-authored 2026-12-25, per the operator's "plenty of work left even before UI/UX"
> and the evidence order in [`ImprovementList.md`](ImprovementList.md) §2 (TAB-backed).
> Builds on: [#53][53] (name + nickname = one person), the people layer (`ntnrt/nlp/people.py`,
> `ntnrt/nlp/referents.py`), the clean report (`ntnrt/nlp/clean_report.py`).

## 1. Mission

The remaining identifier faults are not a vocabulary problem. Every measured miss is
one *string* the rules did not know, while the *person* behind the string is known:

| Measured fault | Example | Why it is an alias problem |
|---|---|---|
| Nickname stays | "neighbors call 'Fireball'" | The person is known; the nickname is a second string for them that no rule resolves to a person. |
| One person, two labels | (fixed by #53 for name+nickname; still open when the alias is introduced *without* a naming phrase) | Same person, two mentions, no identity link between them. |
| Same surname merged | "Officer Lane" / "S Sergeant Lane" | The identity link is over-eager; the people layer must keep them apart. |
| Words taken for people | "agent ID 5501", "600 Block", "I called Lone Star" | The string looks like a person mention; the identity layer should say what it is not. |

The published principle is TAB's (arxiv 2202.00443): **anonymization must go beyond
detecting predefined categories and mark which spans ought to be masked to conceal
identity — including co-reference.** The project already implements half of this
(pronouns resolve to people, `ReferentTracker`). What is missing is the identity
layer *underneath* it: an alias table that every consumer — report labels, details,
p43, actors — asks instead of matching strings.

**Mission, one line:** resolve every mention in a narrative to the person it denotes,
then label the person — and prove it on fresh text, not on sets already read.

## 2. Where we start (grounded in the code, 2026-12-25)

- `ReferentTracker` (`referents.py`) already resolves pronouns with the "unique in
  discourse" rule (CogNIAC-style) and tracks names via `full_name()` (word-subset
  match, `are_two_people()` guards male/female and police/medical clashes).
- `who_is_meant()` (`people.py`) settles every person once per narrative; reports,
  events and reference chains all ask it. This is the right seam.
- Nickname patterns exist in `clean_report.py` (`_NICKNAMED`, `_NICKNAMED_BY_MANY`,
  `_TITLE_AS_NAME`, …) but they serve the *clean* report only; they do not feed the
  people layer, so "Fireball" never becomes a person anywhere else.
- `p43` (actor resolution) still uses its own older rules (STATE §6.3) — the
  ImprovementList §4 cleanup item, and a natural consumer of the new layer.
- The accusation work (#80) closed at 17% missed on new text; the identifier work
  is the next evidence-backed item, and it is **mechanics** (the people/label layer),
  not detection rules.

## 3. The idea

**An `Identity` layer: one table of people per narrative, filled by every mention
pattern, asked by every consumer.**

1. **Person identities**, not strings. Each person gets an identity id; mentions
   (full name, bare surname *when unique*, nickname, introduced description like
   "the guard", possessive "my manager") link to identities.
2. **Alias links from the text, never from a list.** The existing nickname patterns
   (`_NICKNAMED*`) become *evidence for an alias link*, not just clean-report
   markers: "a man they call Big Red" links "Big Red" to the person "the man"
   denotes — when the text leaves exactly one candidate (the project's existing
   uniqueness discipline, extended from pronouns to aliases).
3. **Splitting where it is earned.** "Officer Lane" and "Sergeant Lane":
   `are_two_people()` already says they cannot be one person; the identity layer
   makes that decision visible and permanent instead of a per-consumer guess.
4. **Consumers ask the layer, not the text.** Report labels, `report.details`,
   p43 actor resolution, witness marking — one source of "who is meant", killing
   the p43 divergence (STATE §6.3) as a by-product.

The posture is unchanged: **naming the wrong person is worse than naming nobody.**
Every link needs textual evidence and uniqueness; an unresolved mention stays
unresolved (and the report says so, as today).

## 4. Scope

**In:**
- `ntnrt/nlp/`: an identity module (new, e.g. `identity.py`) + wiring into
  `people.py` / `referents.py`; nickname patterns shared with `clean_report.py`
  instead of duplicated.
- p43 switched to the shared layer (the §4 cleanup item — same capability, one rule).
- Regression tests on the measured faults above + a fresh measurement (§6).

**Out (deliberate):**
- No heavy model, no `nlp` extra (LLM_VS_NLP_POSITIONING: the heavy-model route is
  against project positioning; if ever used it must propose-and-let-the-rules-decide).
- No change to accusation detection or the weight table (#80 is closed and measured).
- No change to the platform (`factualreport/`, `factualexec/`) public APIs; the
  Engine's contract stays "one narrative in, one report out".
- No new dependency (spaCy + stdlib only, as today).

## 5. Build order (bits)

| Bit | Deliverable | Depends on | Gate |
|-----|-------------|-----------|------|
| **A1** | Identity table: person identities + mention→identity links for names, surnames-when-unique, possessives; `are_two_people` splits become first-class; unit tests on the measured faults | — | suite green, tape/golden green |
| **A2** | Alias links from nickname patterns (shared with clean report): "call 'X'" evidence links X to the unique candidate; ambiguity keeps X unlinked | A1 | suite + golden + tape; round-trip (`details=separate`) still exact |
| **A3** | Consumers switch to the layer: p43 actor resolution, witness marking, details file; the §4 "shared act between two officers" and "same surname merged" faults get regression tests | A2 | suite green; no report wording change without a measured reason |
| **A4** | **Fresh measurement** (see §6) and publish, whatever the figure is | A3 | milestone doc like the accusation milestone: fixed before reading, both judges, old-vs-new code |

Each bit lands as its own PR, fetched-first against `origin/main` and checked
against open PRs before any work starts (standing lesson).

## 6. Measurement plan (fixed before any reading, per the project's discipline)

- **Fresh set only.** Every sample read so far (samples 1–3, the 134 stories, the
  step-4 blind narratives) is used up for this question. A new sample is drawn from
  the CFPB archive (`.cache/cfpb/`, on this machine) excluding everything read before,
  fingerprints locked the same way (`data/judging/` discipline).
- **The fault table, not a new goal.** The improvement list §2 faults are counted on
  the fresh set *before and after* (old code vs new code, same marks — the two-judge
  method of #80), because these are mechanics faults, not detection goals: the test
  is "did the measured fault class shrink, and did nothing else move".
- **Nothing ships on seen text.** A bit is done when its regression tests pass AND
  A4's fresh figure moves in the right direction or is published honestly.

## 7. Risks / honest notes

- **Alias linking can over-reach.** "I called Lone Star" must stay not-a-person.
  The uniqueness discipline plus `proper_names.py`'s verdicts are the guard; A2's
  gate includes the hard/extreme cases.
- **The small model misreads long sentences** (the project's recorded #1 mechanics
  fault). The identity layer inherits that limit; it does not fix the parse.
- **Two sessions.** This is mechanics-adjacent to the other session's detection
  domain; the fetch-first + open-PRs rule is repeated at every bit, and A1–A3 stay
  inside `ntnrt/nlp/` identity/people/p43 code, which the improvement list claims
  for this pass.
- **Worth less than it looks?** Possibly: the nickname fault is ~1 of a small set.
  If A4's fresh measurement says the fault class is tiny, the honest move is to
  publish that and stop — the list's own conclusion is that measurement precedes
  code, and this SDD puts the measurement inside the build (A4), not after it.

## 8. Non-goals

- No forum, no verdicts, no platform surface (SDD-001's territory, and it is
  feature-complete at 0.5.0).
- No declaration of pre-alpha: the road-to-pre-alpha exit checklist stays unticked
  until the operator ticks it; this SDD does not touch that declaration.

[53]: https://github.com/cyberpunk042/Narrative-to-Neutral-Report-Transformer/pull/53
