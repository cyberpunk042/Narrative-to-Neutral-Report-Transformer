# Where NTNRT can still improve — a list, with the research behind it

| | |
|---|---|
| **Status** | **A list, not a plan.** Nothing here is built or promised. It gathers the faults the project has already measured and left open, and asks what is known online about each. [Lifecycle](../PROJECT_GOVERNANCE_AND_PLANNING.md#7-document-lifecycle) |
| **Created** | 2026-12-25, after the details milestone closed and the structural accusation method landed |
| **Method** | Every fault below is one the project itself measured and wrote down (STATE_OF_NTNRT.md §6, the milestone "what went wrong" tables). The research column is what was found online; sources are linked. Nothing here was read in full unless the link says so. |

The question this answers: *after a pull, and looking at the latest, can we still make
improvements to the rules and mechanics of NTNRT?* Yes — but the honest answer is that
the biggest remaining gains are **not** in adding more words to the lists. The project
has already learned that lesson twice (the quality milestone: 8% on seen text, 40% on
new; the two-judge test: the rules "help little on new text"). So the list is ordered by
what the evidence supports, not by what is easy to add.

---

## 1. Accusations that still pass through (STATE §6.2)

**The fault.** About 1 in 4 accusations in real bank complaints is stated as fact and
not listed either. The reasons the project recorded: words broken by the source
("fo rced me"), misspellings in a new way ("corrrupt"), run-on sentences the small model
misreads, and an offence named in passing ("evidence of fraud"). The two-judge test put
the new-text figure at **40% neither marked nor listed** (goal 15%), split about half
ordinary words in an unexpected form, half phrases with no accusing word.

**What is already done.** The word/phrase pass (#50) and the structural idiom method
(#54) attack exactly this split. The second sample (`data/judging/sample2.json`) is drawn
and locked to measure them. **These are unmeasured until that judging runs** — that is
the single most important open item, because an unmeasured rule is what got the first
attempt to 40%.

**What the research says.**

- **Subjectivity / offensive-language classification is a mature task, but its models are
  trained on the wrong text.** HateBERT (arxiv 2010.12472) retrains BERT on abusive
  language and beats a general model on offensive/abusive/hate datasets; stereotype
  detection work (arxiv 2203.14349) shows multi-task learning across "neighbouring"
  abuse tasks helps. **But** these are trained on Reddit/social media, not on first-person
  consumer or police complaints, and they classify *whole documents*, not *spans*. The
  project's constraint is span-level and attribution-level ("is the narrator asserting
  this about someone else"), which none of these models give. So: a useful idea (a span
  classifier as a second opinion), not a drop-in replacement, and it would need the
  `nlp` extra (transformers + torch) which is deliberately not a core dependency.
- **The project's own positioning already rejects the heavy-model route** for this:
  docs/LLM_VS_NLP_POSITIONING.md and the quality milestone's "a larger model costs too
  much" (STATE §5.16). Any classifier must respect that: it proposes, the rules decide,
  and it must run offline or not at all.

**Measured on 2026-12-25** ([two judges again](../milestones/two_judges_again.md)): 39% neither marked nor listed on new text, the same with #50 and #54 and without them. The structural method did not move the figure.

**Verdict, written before that measurement.** The next real gain here is **measurement, not more rules**. Run the two-judge
scoring on sample2. If the structural method moves the figure, extend it carefully; if
not, the span-classifier idea is the only remaining lever and it is expensive.

---

## 2. Identifiers that stay, and kinds that are wrong (details milestone, "what went wrong")

**The fault.** Across the four measured sets the project recorded, still open:
nicknames that stay ("neighbors call 'Fireball'"), numbers that stay ("badge number 22",
"student number, 2024-0387", "appeal number PPA-2024-12045"), words taken for people
("agent ID 5501", "600 Block", "I called Lone Star"), and one person getting two labels
when a name and a nickname both appear (8 of 8 on the third set, since fixed by #53).

**What is already done.** #48, #52, #55, #58, #59 have been chipping at these; #57 made
reports ~30% faster. The number-kind list now counts a kind only with "number"/"ID", so
"a loan of 12000 dollars" stays.

**What the research says.**

- **The Text Anonymization Benchmark (TAB, arxiv 2202.00443)** is the directly relevant
  published work, and the project already cites it. Its key idea matches this fault:
  anonymization must go *beyond* detecting predefined categories and mark **which spans
  ought to be masked to conceal identity**, including co-reference. That is exactly the
  nickname problem — "Fireball" and "the man my neighbors call Fireball" are one person,
  and a category-only detector misses the alias. TAB's lesson: **track the person, not the
  string.** #53 (name + nickname = one person) is the right direction; the open nicknames
  are the cases where the alias is never resolved to a person.
- **Anoppi** (the Finnish court-decision anonymizer the project cites) uses kind+number
  labels, which is what NTNRT's `[Badge 1]` scheme already is. No new lever there.

**Verdict.** The remaining identifier gains are **coreference/alias resolution**, not more
kinds. "Resolve every mention to the person it denotes, then label the person" is the
TAB-backed principle. This is mechanics (the people/label layer), and it is where the
"two labels for one person" and "nickname stays" faults live. Worth a focused pass, but
it must be measured on a fresh set, not on the sets already read.

---

## 3. True events that are missing (STATE §6.3)

**The fault.** About 1 in 3 real acts is in neither list. Reasons recorded: the small
model misreads long sentences without commas; a *thing* acts and NTNRT does not know it
("Both displays went blank"); the story is in the present ("We notify Dispatch"); the act
stands inside what somebody said or found out ("I found they had deferred my loan"). And
the "sentences without a listed event" list is itself incomplete — about 1 real sentence
in 10 is in no section except the narrative.

**What the research says.** This is open-domain event extraction from narrative, and the
arxiv searches for it returned nothing directly applicable to short first-person
complaints (the queries came back empty). The honest read: **there is no published method
that fits this niche** (80–350 word first-person complaints, span-level, offline). The
project's grammar-model-plus-rules approach is a reasonable fit; the gap is the small
model's parse of long/run-on sentences, which is a *model quality* problem, and the
project already decided a larger model "costs too much" (STATE §5.16).

**Verdict.** Low priority and hard. The "thing acts" and "act inside reported speech"
cases are genuine mechanics gaps that a careful rule could catch (e.g. treat a inanimate
subject with a human-affected object as an event; look inside `found that …` clauses). But
each would need measurement on new text, and the archive sample is already committed to
the accusation question. Do not start this until the accusation measurement is done.

---

## 4. Mechanics and robustness (smaller, older faults)

From the milestone "still open" and STATE §6.3, the cheap ones:

- **"Suspect"/"attacker" stay in the narrator's own text** (only labels/events changed).
  A rule could relabel these in the narrative too, but risks over-reach; needs measurement.
- **A shared act between two officers can be lost** ("Sergeant Blake and Officer Marsh …
  stopped me"). Coordination handling; old fault.
- **ITEMS DISCOVERED lists wrong things** ("arm"). Older than the details milestone.
- **An all-caps narrative is read badly.** A normalization pre-pass (lower-case before the
  parse, restore capitalisation after) is a contained mechanics fix.
- **p43 actor resolution still uses its own older rules** while everything else now asks
  the single people layer (#47). Unifying p43 is cleanup, not new capability.
- **Two people with the same surname can be merged** ("Officer Lane" / "S Sergeant Lane").
  The people layer should keep them apart; a regression test would confirm.

**Verdict.** These are real but each is small and each needs a measurement to prove it
helped rather than hurt. They are the right kind of work *between* measurement runs.

---

## What this list concludes

1. **Done on 2026-12-25; the rules did not help ([result](../milestones/two_judges_again.md)).** The highest-value next step is not code — it is the two-judge scoring of sample2.
   Everything in §1 is unmeasured until then, and the project's own history says an
   unmeasured rule is how the first attempt reached 40%.
2. **After that, the mechanics with published backing are alias/coreference resolution**
   (§2, TAB-backed) and the contained robustness fixes (§4).
3. **The heavy-model route (span classifiers, larger LLMs) is against the project's own
   positioning** and the `nlp` extra is deliberately optional. If ever used, it must
   propose-and-let-the-rules-decide, and run offline or not at all.
4. **Nothing here is built.** This is a list to choose from, in the order the evidence
   supports.

---

## Sources

Read as abstracts or summaries, not in full, unless marked.

- [TAB: The Text Anonymization Benchmark (arxiv 2202.00443)](https://arxiv.org/abs/2202.00443) — abstract read in full. Span-level masking + co-reference; the alias-resolution principle behind §2.
- [HateBERT (arxiv 2010.12472)](https://arxiv.org/abs/2010.12472) — abstract. Abusive-language detection; trained on Reddit, document-level, not span-level. §1.
- [Stereotype Detection multi-task (arxiv 2203.14349)](https://arxiv.org/abs/2203.14349) — abstract. Neighbouring-task learning for abuse-adjacent detection. §1.
- [Czech subjectivity dataset (arxiv 2204.13915)](https://arxiv.org/abs/2204.13915) — abstract. Subjectivity classification benchmark; movie reviews, not complaints. §1.
- Project-internal: `docs/STATE_OF_NTNRT.md` §6.2/§6.3, `docs/milestones/details_milestone.md` "what went wrong" tables, `docs/milestones/two_judges.md`, `docs/milestones/quality_milestone.md`, `docs/LLM_VS_NLP_POSITIONING.md`.
