# Events milestone: no act disappears in silence

| | |
|---|---|
| **Status** | **Proposed.** Nothing is built. Waits for the project owner's approval and the decisions of [12](#12-decisions). [Lifecycle](../PROJECT_GOVERNANCE_AND_PLANNING.md#7-document-lifecycle) |
| **Asked for** | By the project owner on 2026-12-25: "Write events milestone" |
| **Stage** | NTNRT, the list SENTENCES WITHOUT A LISTED EVENT |
| **Builds on** | [Quality milestone](quality_milestone.md), whose open decision it takes up · [Accusation milestone](accusation_milestone.md), whose method it reuses |
| **Bound by** | [`SCOPE_AND_ETHICS.md`](../SCOPE_AND_ETHICS.md), above all §4 |

**Contents:** [1 Purpose](#1-purpose) · [2 Where we start](#2-where-we-start) · [3 The idea](#3-the-idea) · [4 The trial](#4-the-trial) · [5 Other ways](#5-other-ways-and-why-not) · [6 Scope](#6-scope) · [7 Plan](#7-plan) · [8 Done means](#8-what-done-means) · [9 Ethics](#9-ethical-considerations) · [10 Risks](#10-risks) · [11 Reasons to stop](#11-reasons-to-stop) · [12 Decisions](#12-decisions) · [13 Sources](#13-sources)

---

## 1. Purpose

About 1 true act in 3 from real narratives is in neither event list of the report. Somebody who reads only the lists does not learn of it.

This milestone does not promise to list these acts as events. It promises that **the report says where they are**: every sentence is shown, and those that probably tell of an unlisted act are pointed out, in the narrator's own words.

The project owner's rule stays: "the goal is not to consume the earth, on the contrary, OPTIMIZE". No heavy model, and no new dependency.

## 2. Where we start

Four samples of real narratives, 210 together, with 941 acts written down before NTNRT ran on them ([STATE 5.14 to 5.16](../STATE_OF_NTNRT.md#514-the-events-that-real-writers-tell)). With today's program (0.5.0):

| | Acts | Share |
|---|---|---|
| Under OBSERVED EVENTS | 455 | 48% |
| Under EVENTS WITH AN UNCLEAR PERSON | 194 | 21% |
| **In neither** | **292** | **31%** |

On text that played no part in any fix it was 34 and 35%.

**Where the 292 missing acts are.** Nobody had counted this before:

| The sentence with the act ... | Acts | Share of the missing |
|---|---|---|
| **stands under SENTENCES WITHOUT A LISTED EVENT**, not pointed out | 165 | **57%** |
| stands in another section, for example denials or reservations | 54 | 18% |
| **is in no list, or only because of another act in it** | 70 | **24%** |
| could not be found automatically | 3 | 1% |

**What follows:**

- **Most missing acts are printed already, but nobody can tell.** The list has 3 to 4 sentences per report. Only 1 in 5 of them tells of a missing act. The others are requests, opinions and descriptions.
- **70 acts, 7% of all, leave no trace.** In "I returned the keys and left my address" (invented), the first act can be listed and the second not. Nothing says so.
- **About 1 sentence in 10 is in no section except the narrative** (653 of 6,267, [quality milestone](quality_milestone.md#step-3-one-honest-list-result)). Most tell of no act, some do.

These counts are automatic. A few acts are counted as missing only because the report words them differently, so the true figures are slightly better.

## 3. The idea

**Two parts. The first is certain, the second must prove itself.**

**A. Nothing is silent.** Every sentence of the narrative stands in a section. Those that are in none today get their place in the list, with a plain reason. Then the note "this list is not complete" can go.

**B. A small table points.** As with accusations, an AI reads once, during development, and marks the acts in public narratives. From these marks a program computes weights for words and their grammar: "received" with a subject speaks for an act, "would" before it speaks against one. NTNRT gets only the table and adds up.

What the reader sees then (invented example):

```
SENTENCES WITHOUT A LISTED EVENT

  These may tell of an event:
    • "left": I returned the keys on Monday and left my address at the desk.
    • "moved": The clerk I talked to moved my file to another office.

  The others:
    • Please help me with this matter.  (NTNRT did not recognize who did what)
```

**What it may do: point.** It never writes an event line, never names who acted and never changes a sentence. This is the main safeguard. Guessing who did what is how a report comes to say "Reporter hit Officer Smith". A wrong pointer costs a glance.

## 4. The trial

A quick trial on 2026-12-25, to see whether the plan is worth writing. **It is no result.** The table learned from the marked acts of the same samples; each narrative was scored by a table made from the others (five parts, taken in turn, two random divisions). It sees the word, its neighbours and its grammar, which NTNRT has already worked out for every report.

| Entries per report | Missing acts pointed out | Entries that point at a missing act |
|---|---|---|
| 0.5 | 20 to 22% | 58 to 64% |
| **1.0** | **36%** | **50%** |
| 1.5 | 46 to 47% | 43 to 44% |
| 2.0 | 52 to 54% | 37 to 38% |

**It still grows.** At 1 entry per report:

| Narratives learned from | about 40 | about 80 | about 160 |
|---|---|---|---|
| Missing acts pointed out | 25 to 29% | 31 to 32% | **36%** |

160 narratives are very few. The accusation table learned from 2,399. If each doubling keeps bringing 4 to 5 points, 1,100 narratives would give about 48%. That is a guess, and step 2 tests it.

**Some "wrong" entries were right.** Among the 40 strongest are sentences like "We smelled smoke" and "I did the repair" (reworded). They are acts that nobody had written down. So the marks have gaps, and the true share of useful entries is higher than the table says. How much higher was not counted.

**Weak points of the trial:**

- The author of NTNRT wrote the list of acts.
- Rules of NTNRT were made from at least three of the four samples, so what is still missing there is what rules could not reach.
- The length of the list was set on the texts that were scored.
- 11 of the 292 missing acts could not be tied to one word and are left out here.

## 5. Other ways, and why not

| Way | Why not |
|---|---|
| More rules | The last three measurements on new text brought 4 and 5 acts in 100, then 1 in 75 ([5.15](../STATE_OF_NTNRT.md#515-the-events-that-were-still-missing), [5.19](../STATE_OF_NTNRT.md#519-police-stories)) |
| A larger grammar model | Tried: 61 or 68 acts missing instead of 75, for more than 30 times the download ([5.16](../STATE_OF_NTNRT.md#516-less-work-for-the-same-report)). The published scores say the same: [0.899][sm] for the small model and [0.903][lg] for the large one, on edited text |
| Let the table write event lines | It knows that something happened, not who did it. Wrong lines would rise, and they do the most harm |
| A neural event finder | The best model of the best known study needs BERT and reaches [73.9 F1][litbank] on novels. Too heavy, and nobody can read its numbers (SCOPE §4) |
| An AI model for every report | Finds the most, but needs a server or a large download, and may answer differently each time |
| Say nothing more than "a person must compare" | True, and it stays in the report. But 7% of the acts give that person no hint at all |

**What research says about the parts:**

- **Marking verbs alone is no answer:** [28.7 F1][litbank] on novels. Whether something really happened depends on the words around it. The table sees those.
- **Splitting long sentences into clauses first** has helped others to [find more facts][openie] with a plain classifier.
- **Labels made by an AI can teach a small model** [about as well as human ones][distil], but they [add noise in event detection][noise]. So the result is tested on new text, with other judges.
- **People disagree too.** Agreement on what counts as an event was [0.78 on news and 0.87 on web text][iaa] in two older projects. No program can be expected to reach 100%.

## 6. Scope

**In scope:** the list SENTENCES WITHOUT A LISTED EVENT in the printed report and the data, the table, the scripts that make it, and a measurement on new text.

**Not in scope:**

- New lines under OBSERVED EVENTS or EVENTS WITH AN UNCLEAR PERSON. Both stay exactly as they are.
- Acts that are told as somebody else's words. They have sections of their own.
- Languages other than English.
- Learning on the user's machine.

**Real complaints about work or housing: none found.** Injury reports of the [workplace safety agency OSHA][osha] are public, but the employers write them, not the people concerned. For [whistleblower complaints][whistle] no file can be downloaded, and access is restricted. [New York's housing complaints][nyc] are public, but nothing shows that they contain the tenant's own text. So this milestone can test such stories only with invented ones, and says so.

## 7. Plan

Each step is its own pull request. `main` keeps working.

| Step | What | Stop or go |
|---|---|---|
| **1** | **Nothing is silent** (part A). Every sentence stands in a section, in the printed report and in the data. No AI, no table | Old tests pass. 0 sentences without a place in all real texts used so far. Useful even if everything after it stops |
| **2** | **Does it grow?** An AI reader marks the acts in 960 public narratives: 720 bank complaints and 240 aviation reports. Draw the curve of section 4 again, scored on the same samples. Only `scripts/`, `data/` and `docs/` change | **Go** if, at 1 entry per report, at least **45%** of the missing acts are pointed out (trial: 36%). Otherwise **stop** and publish the curve |
| **3** | **Build it.** The table as a readable file, the code that adds up, and the list in two parts. More narratives only if the curve still rises | Old tests pass. Both event lists word for word as before on all test texts. At most 5 ms more per report |
| **4** | **Measure it.** 240 new narratives that nobody has read (180 bank, 60 aviation) and the 134 invented stories of `data/eval/`. Two AI judges, old and new code on the same marks, everything fixed in advance | [8](#8-what-done-means) |

**What it costs, once.** Marking 960 complaints for accusations took about 620,000 tokens. Acts are about five times as frequent, so more has to be written down: roughly 800,000 for step 2, and less than half of that for step 4. After that, no AI model runs for any report.

## 8. What "done" means

| | Today | Goal |
|---|---|---|
| Sentences in no section except the narrative (step 1) | 10% | **0** |
| **Acts that are neither listed nor pointed out**, of those both judges marked | about 1 in 3 | **20% or less** |
| Entries that point at no missing act, by both judges | | **50% or less** |
| Entries per report | 0 | **1.5 or fewer** |
| Changed lines in the two event lists | | **0** |
| Time per report | | **At most 5 ms more** |

"Pointed out" means the first part of the list. A sentence in the second part does not count, although the reader can find it there.

**Published next to it, whatever it says:** the acts missing from both event lists. This milestone does not lower that figure, and nobody should be able to read the 20% as if it did.

These are goals, not promises. At 1.5 entries per report the trial would leave 17% on its own samples, and about 19% on text where 35% are missing. That is almost no margin. And 56% of its entries would point at no missing act, so it would miss that goal. The larger table has to bring the rest.

## 9. Ethical considerations

| Question | Answer |
|---|---|
| Can it harm the reporter? | Less than today. An act that is lost in silence can cost them their case. A pointer quotes their own words |
| Can it put a false act on somebody? | No line is written, and nobody is named beyond the reporter's own sentence. The heading says "may" |
| Does it break "no opaque models"? | No, but it is a second use of learned weights, and SCOPE §4 allows only the first. It gets a sentence about it in step 3. Decision 2 |
| Whose texts are used? | The same public sources as before, with personal details removed by the publisher. They stay on one machine. Police records are not used for teaching |
| Can the table give a text away? | Only patterns found in at least three narratives are kept, and names are left out, as in the accusation table |

## 10. Risks

| Risk | Answer |
|---|---|
| The reader and the judges disagree on what an act is | One written definition with examples, fixed before anybody reads. The trial showed the weak point: does "I noticed" count? Agreement is published |
| It learns the language of banks only | A quarter of the teaching texts are about aviation. Step 4 shows both groups and the invented stories separately |
| The model that teaches also judges | In step 4 the second judge is a model that made none of the teaching marks |
| The list gets too long | At most 1.5 entries per report on average. Step 1 adds about 1 sentence per report to the second part |
| The grammar is misread, and the table relies on it | It also sees the bare words. The teaching texts are misread in the same way, so it can learn from that |
| The curve flattens | That is what step 2 is for. It changes no program code |

## 11. Reasons to stop

- Step 2 misses its mark. Step 1 stays, and the documents say that this is the limit of small methods.
- The judges do not agree on what an act is. Then no figure means anything.
- The table works for one kind of text only.

## 12. Decisions

| # | Question | Recommendation |
|---|---|---|
| **1** | Point at missing acts instead of listing them as events? | **Yes.** A guessed event line can state something that never happened. This is the core of the plan |
| **2** | May NTNRT use learned weights for this second list? | **Yes,** under the same terms: readable, fixed, nothing learned from users. Without a yes, only step 1 is done |
| **3** | Show every sentence, also those that tell of no act? | **Yes.** The open decision of the quality milestone. About 1 more sentence per report, and nothing is silent any more |
| **4** | Which goal? | **20% neither listed nor pointed out,** with at most 1.5 entries per report |
| **5** | Stop after step 2 if the mark is missed? | **Yes.** No second attempt with small changes |

## 13. Sources

The web sources were read as search summaries, not in full.

- Project: [STATE](../STATE_OF_NTNRT.md) 5.14 to 5.16, 5.19 and 6.3 · [quality milestone](quality_milestone.md) · [accusation milestone](accusation_milestone.md) · [`SCOPE_AND_ETHICS.md`](../SCOPE_AND_ETHICS.md) §4
- Finding events in stories: [Sims, Park and Bamman 2019][litbank]
- Clauses and a plain classifier: [Angeli et al. 2015][openie]
- Learning from an AI's marks: [Pangakis and Wolken 2024][distil] · noise in event labels: [SNaRe][noise]
- Agreement between readers: [table in a paper of 2019][iaa]
- Grammar models: [small][sm] · [large][lg]
- Public texts: [OSHA injury reports][osha] · [OSHA whistleblower data][whistle] · [New York housing complaints][nyc]
- The scripts of the count and the trial are not in the repository yet. They come with step 2.

[litbank]: https://aclanthology.org/P19-1353/
[openie]: https://nlp.stanford.edu/~angeli/papers/2015-acl-openie.pdf
[distil]: https://arxiv.org/html/2406.17633v1
[noise]: https://arxiv.org/pdf/2502.17394
[iaa]: https://arxiv.org/pdf/1908.11443v1.pdf
[sm]: https://huggingface.co/spacy/en_core_web_sm
[lg]: https://huggingface.co/spacy/en_core_web_lg
[osha]: https://www.osha.gov/severeinjury/index.html
[whistle]: https://catalog.data.gov/dataset/whistleblower
[nyc]: https://catalog.data.gov/dataset/housing-maintenance-code-complaints-and-problems
