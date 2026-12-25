# Accusation milestone: a weight table instead of longer word lists

| | |
|---|---|
| **Status** | **Done: all three steps, every goal reached.** The table is part of NTNRT ([15](#15-step-2-built)) and stays on ([16](#result-the-goals-are-reached)). Approved by the project owner on 2026-12-25 ("Approve and start step 1"), with the recommendations of [12](#12-decisions). [Lifecycle](../PROJECT_GOVERNANCE_AND_PLANNING.md#7-document-lifecycle) |
| **Asked for** | By the project owner on 2026-12-25: "Plan a new method" |
| **Stage** | NTNRT, the list PLEASE CHECK |
| **Builds on** | [Two judges](two_judges.md) · [Two judges again](two_judges_again.md) · [Quality milestone](quality_milestone.md) |
| **Bound by** | [`SCOPE_AND_ETHICS.md`](../SCOPE_AND_ETHICS.md), above all §4 |

**Contents:** [1 Purpose](#1-purpose) · [2 Where we start](#2-where-we-start) · [3 The idea](#3-the-idea) · [4 The trial](#4-the-trial) · [5 Other ways](#5-other-ways-and-why-not) · [6 Scope](#6-scope) · [7 Plan](#7-plan) · [8 Done means](#8-what-done-means) · [9 Ethics](#9-ethical-considerations) · [10 Risks](#10-risks) · [11 Reasons to stop](#11-reasons-to-stop) · [12 Decisions](#12-decisions) · [13 Sources](#13-sources) · [14 Step 1](#14-step-1-does-it-grow) · [15 Step 2](#15-step-2-built) · [16 Step 3](#16-step-3-measured-on-new-text)

---

## 1. Purpose

A report may not repeat an accusation as if it were a fact. When this milestone began, about 4 in 10 accusations on new text got no sign at all: no "allegedly", and no entry under PLEASE CHECK. The person who reads the report was not warned.

This milestone tries to warn about more of them, without a longer list of false alarms and without a heavy model. The project owner's rule stays: "the goal is not to consume the earth, on the contrary, OPTIMIZE".

## 2. Where we start

Two samples of real complaints, 479 together, read by two AI judges:

| | First sample | Second sample | Goal until now |
|---|---|---|---|
| Neither marked nor listed, second judge | 40% | 39% | 15% |
| The same, passages both judges marked | 33% | 30% | |
| Entries under PLEASE CHECK that neither judge marked | 43% | 49% | 33% |

**What is known:**

- **More words do not help.** Two rounds were measured on new text: 44% to 40%, then no change.
- **A third of what is missed has no accusing word.** "They strung me along" is in no list.
- **Missing consent is about a quarter of it.** "I never agreed to that". A rule for this alone would bring the 30% to 23% at best.

**The goal of 15% was too strict, and nobody had noticed.** The first judge read every text with care, and still did not mark 26% (first sample) and 21% (second) of the passages that the second judge marked. A program cannot be expected to agree with one reader more than another careful reader does. Agreement between readers is [no hard limit][iaa], but it is a good reference. See decision 2.

## 3. The idea

**An AI reads once, and a small table remembers.**

1. An AI judge marks the accusations in public complaints, with the instruction that both tests used. This happens **once**, during development.
2. From these marks, a program computes a **weight for each word and short word pattern**: "without my" speaks for an accusation, a "told" nearby speaks against it, because then it is often somebody else's words.
3. NTNRT gets only the **table**. For each word it adds up the weights of the word, its neighbours and its letter groups. If the sum is high enough, the passage is listed under PLEASE CHECK.

This is a linear model, one of the oldest methods there is.

| Demand | How it is met |
|---|---|
| Small | About 430 KB and 2 ms per report in the trial. The language model has 12 MB, a report takes 100 to 200 ms |
| No new dependency | NTNRT only adds numbers. The training needs scikit-learn, on the developer's machine only |
| Same result every time | A fixed table |
| Can be explained | The table is a readable file. For each entry, the words that counted can be named. [Rudin][rudin] argues for models of this kind where decisions matter |
| Does not learn from users | The table is made before release and never changes on the user's machine |

**What it may do: warn.** It only adds entries to PLEASE CHECK. It never writes "allegedly", never changes a sentence and never removes one. A wrong entry costs a glance, a wrong change would damage the report.

## 4. The trial

A quick trial on 2026-12-25, to see whether the plan is worth writing. **It is no result.** Both samples were used, so each complaint was scored by a table made from other complaints (five parts, taken in turn).

The table's list **replaces** today's list here. "Marked" passages count as today.

| | Entries per report | Missed, second judge | Missed, both judges | Useless entries |
|---|---|---|---|---|
| **Today** | 0.42 | 39% | 31% | 46% |
| Table, same length | 0.40 | 39 to 40% | 33 to 34% | **40 to 42%** |
| Table, longer list | 0.60 | **34 to 35%** | 29 to 30% | 51 to 52% |
| Table, twice as long | 0.80 | **31 to 32%** | **27 to 28%** | 58 to 59% |

So a table from only 383 complaints is already about as good as all the word lists together. **It is not better yet.** What speaks for it is how it grows, at 0.80 entries per report:

| Complaints learned from | 60 | 120 | 240 | 383 |
|---|---|---|---|---|
| Missed, second judge | 44 to 48% | 38 to 41% | 33 to 34% | 31 to 32% |
| Useless entries | 77 to 83% | 69 to 71% | 62% | 58 to 59% |

Both fall with every step and have not stopped, but the steps get smaller. Word lists stopped long ago. **How far it goes, nobody knows.** Step 1 finds out.

**Other findings:**

- **The table finds the consent group by itself.** "I never" and "without my" have the two highest weights among words and pairs.
- **Patterns from fewer than three complaints can be left out** at no measurable loss. This keeps single people's words out of the table.

**Weak points of the trial:**

- The table learned from the second judge and was scored by the same judge. This flatters it. The column for both judges suffers less.
- The length of the list was set on the texts that were scored.
- Only two random divisions were tried. The ranges show those two, no statistical range.

## 5. Other ways, and why not

| Way | Why not |
|---|---|
| More words and idioms | Measured twice, no gain |
| One rule for missing consent | Reaches 23% at best, and the table learns it anyway |
| A larger language model for grammar | Tried on 2026-12-24: 8 of 35 missed instead of 10, for 30 times the download ([STATE 5.16](../STATE_OF_NTNRT.md#516-less-work-for-the-same-report)) |
| Small word vectors ([Model2Vec][m2v]: 8 to 30 MB) | Knows related words, so it may do better. But nobody can read its numbers, and SCOPE §4 forbids that. Not tried |
| An AI model for every report | Finds the most, but needs a server or a large download, and may answer differently each time. It could be added to the optional AI review later |
| A finished data set | None found for accusations. The nearest is about [who blames whom in news][blame] |

**What research says about the parts:**

- Linear models are often [as good as large ones][linear] in sorting texts, at a small part of the cost. For small data the sources disagree.
- Learning from an AI's marks can cost little: [a median loss of 0.039 in F1 in 14 tasks][distil]. It can also [cost a lot, above all for rare classes][risk]. Accusations are rare: about 1 word in 100 of our samples. So the marks must be good, and the result must be tested on new text.

## 6. Scope

**In scope:** the entries of kind accusation under PLEASE CHECK, the table, the scripts that make it, and a measurement on new text.

**Not in scope:**

- "Allegedly" and every other change to a sentence. The rules decide that, as today.
- Finding out whether an accusation is true.
- Languages other than English.
- Learning on the user's machine.

## 7. Plan

Each step is its own pull request. `main` keeps working.

| Step | What | Stop or go |
|---|---|---|
| **1** | **Does it grow?** Draw 960 complaints nobody has read. An AI judge marks them. Compute the table from up to 1,400 complaints and draw the curve of section 4 again, scored on the 479 that both judges read. Only `scripts/` and `docs/` change | **Go** if, at 0.80 entries per report, at most **22%** of the passages both judges marked are missed (trial: 27 to 28%). Otherwise **stop**, and publish the curve |
| **2** | **Build it.** The table as a readable file, the code that adds up, and the words that counted for each entry. Decide from the data whether it replaces the word lists or joins them. More complaints only if the curve still falls | Old tests pass. At most 5 ms more per report |
| **3** | **Measure it.** A third sample, 240 new complaints, two judges, old and new code on the same marks, all fixed in advance as before. Also on the invented stories in `data/eval/`, which are about police, work and housing | [8](#8-what-done-means) |

**What it costs, once.** The second judge read 240 complaints in 85 seconds, with 155,000 tokens. Step 1 needs four times that: about 6 minutes and 620,000 tokens. After that, no AI model runs for any report.

## 8. What "done" means

On new text, in step 3:

| | Today | Goal |
|---|---|---|
| Accusations neither marked nor listed, passages both judges marked | 30% | **20% or less** |
| Entries under PLEASE CHECK that neither judge marked | 49% | **50% or less** |
| Entries per report | 0.4 | **1 or fewer** |
| Time per report | | **At most 5 ms more** |
| Sentences changed by the table | | **0** |

The old main figure (second judge alone, 39% today) is published next to it, so that nobody can say the goal was moved to look better.

These are goals, not promises. In the trial, the first two were not reached together.

## 9. Ethical considerations

| Question | Answer |
|---|---|
| Does this break "no opaque models"? | No, but it needs plain words in SCOPE §4: the weights are learned, not written by hand. Each one can be read, and the table never changes by itself. Decision 1 |
| Whose texts are used? | Complaints that people agreed to publish. The bureau removed the names. The texts stay on one machine |
| Can the table give a text away? | Only patterns of at most three words, found in at least three complaints, are kept |
| Can it harm the reporter? | It could make their words look doubtful. So the entry says what it says today: a person should look at this. It does not call anything false |
| Does it take over an AI's prejudice? | It can. Before step 3, the 200 strongest weights are read, and words for groups of people are taken out |

## 10. Risks

| Risk | Answer |
|---|---|
| It learns the language of bank complaints only ("FDCPA") | Step 3 also measures other stories. If it is worse than today there, it is not switched on |
| The judge that teaches also scores | In step 3 the second judge is a model that made none of the training marks |
| The curve flattens | That is what step 1 is for. It costs little and changes no program code |
| The AI marks too much | Known from the first test. Step 1 compares its marks with those that both judges agree on |
| A longer list that nobody reads | At most one entry per report on average |
| A table is harder to repair than a rule | A single wrong weight can be corrected by hand. A new table is made with one command |

## 11. Reasons to stop

- Step 1 misses its mark. Then today's level is the limit of small methods, and the documents say so.
- The table works only on bank complaints.
- Its entries cannot be explained in words that a reader understands.

## 12. Decisions

| # | Question | Recommendation |
|---|---|---|
| **1** | May NTNRT contain weights that were learned, if each can be read and nothing learns on the user's machine? | **Yes, only for PLEASE CHECK.** SCOPE §4 gets a sentence about it in step 2. Without a yes, this plan ends here |
| **2** | Which goal? | **20% of the passages both judges marked,** instead of 15% of one judge's. The reason is in [2](#2-where-we-start). It is easier than the old goal, and the old figure stays published |
| **3** | How long may the list get? | **One entry per report on average.** Today 0.4. A shorter list misses more |
| **4** | Stop after step 1 if the mark is missed? | **Yes.** No third attempt with small changes |

## 13. Sources

The web sources were read as search summaries, not in full.

- Project: [two judges](two_judges.md) · [two judges again](two_judges_again.md) · [`SCOPE_AND_ETHICS.md`](../SCOPE_AND_ETHICS.md) §4 · [`ImprovementList.md`](../future/ImprovementList.md) §1
- Linear models against large ones: [Wahba et al. 2022][linear] · [Linear Classifier: An Often-Forgotten Baseline][linear2]
- Learning from an AI's marks: [Knowledge Distillation in Automated Annotation][distil] · [Feeding LLM Annotations to BERT Classifiers at Your Own Risk][risk]
- Models that can be read: [Rudin 2019][rudin]
- Agreement of readers as a limit: [Boguslav and Cohen][iaa]
- The script of the trial: [`accusation_table.py`](../../scripts/accusation_table.py), since step 1.

## 14. Step 1: does it grow?

**Fixed before any AI read a new complaint:**

- **960 new complaints** ([`learn.json`](../../data/judging/learn.json)), drawn like the samples before. All 981 that were read earlier are left out ([list](../../data/judging/read_before_learn.txt)).
- **The marks:** the same instruction, and the same model as the second judge of both tests. Four separate readers take 240 complaints each. Their marks are used as they are.
- **The method is that of the trial,** with nothing adjusted. Each of the 479 judged complaints is scored by a table made from the other judged ones and all 960 new ones, together 1,343.
- **The figure that decides:** missed passages that both judges marked, at 0.80 entries per report, the mean of three random divisions. **22% or less: go. More: stop.**
- **Where it starts:** without the new complaints the script gives 26.8% (26.1, 26.3 and 28.2%).

### Result: go

**19.0% missed at 0.80 entries per report** (19.5, 19.2 and 18.4%). The limit was 22%.

| | Entries per report | Missed, both judges | Missed, second judge | Useless entries |
|---|---|---|---|---|
| **Today** | 0.42 | 31.1% | 38.8% | 45.5% |
| Table, same length | 0.40 | **28.9%** | **34.9%** | **27.6%** |
| Table | 0.60 | **22.8%** | **27.9%** | **38.7%** |
| **Table (the figure that decides)** | 0.80 | **19.0%** | **24.3%** | **49.2%** |
| Table | 1.20 | 15.9% | 20.9% | 62.4% |

**How it grows,** at 0.80 entries per report:

| Complaints learned from | 60 | 120 | 240 | 480 | 960 | 1,343 |
|---|---|---|---|---|---|---|
| Missed, both judges | 40.0% | 33.1% | 28.6% | 23.2% | 20.6% | **19.0%** |
| Useless entries | 76.3% | 66.8% | 61.6% | 55.7% | 52.6% | **49.2%** |

- **At the same length the table is now better than the word lists in every column.** In the trial it was only equal.
- **The curve still falls,** more slowly: 2.6 points from 480 to 960 complaints, 1.6 more up to 1,343.
- **Both goals of [8](#8-what-done-means) are reached here for the first time together** (20% missed, 50% useless), with almost no margin.

**This is not the final result.** The complaints that are scored were not in the table's lessons, but three things still flatter it:

- One AI model made the marks that teach and the marks of the second judge. If it has a habit, the table learned it and is rewarded for it.
- The threshold for 0.80 entries was set on the scored complaints.
- Everything is about banks and debt collectors.

Step 3 has none of the first two, and looks at the third.

**How the reading went:**

- 978 marks in 960 complaints, 1.0 for each. The second judge made as many in the two tests (497 in 479).
- The four readers opened only their own files and read each one in full. One of them used a search after reading, to tell eleven repeats of one word apart.
- One line could not be placed, because the text has a square bracket there. Its context was made shorter, the mark was not touched. A run before that repair saw no new marks and gave the starting figures again.
- **Cost:** about 620,000 tokens, as estimated, and at most 97 seconds for each of the four readers, who worked at the same time.

**For step 2:** the curve still falls and the margin is small, so another 960 complaints are worth their price. They go into the table that is built.

## 15. Step 2: built

**What was added:**

| What | Where |
|---|---|
| The table: 33,036 weights, one per line, 520 KB | [`accusation_weights.txt`](../../ntnrt/nlp/data/accusation_weights.txt) |
| The code that adds up. No new dependency | [`accusation_table.py`](../../ntnrt/nlp/accusation_table.py) |
| The filters for its entries | `_accuses_nobody` in [`doubtful.py`](../../ntnrt/nlp/doubtful.py) |
| The script that makes and tests the table | [`scripts/accusation_table.py`](../../scripts/accusation_table.py) |

An entry of the table names the words that counted most:

```
• "have my permission" (accusation or judgment; because of: they, did, permission)
```

**960 more complaints.** The curve still fell, so four readers marked another 960, with the same instruction and model as before: 998 marks ([`learn2_marks.json`](../../data/judging/learn2_marks.json)). The table learned from 2,399 complaints.

### Replace the rules' list, or join it?

At 0.80 entries per report, before the filters, mean of three divisions:

| | Missed, both judges | Missed, second judge | Useless entries |
|---|---|---|---|
| Replace | 17.5% | 23.1% | 46.0% |
| Keep only the strong accusing words | 16.7% | 22.5% | 44.4% |
| **Join** | **16.8%** | **23.2%** | **45.5%** |

**It joins.** The figures are nearly equal, and every entry that the rules make today stays. So the promise that no strong accusing word passes in silence still holds.

### The filters

The table does not know who speaks. Its entries are left out in quotes, in questions, in other people's words ("he said they ..."), and when an accusing word is denied or is the narrator's own act ("there was no violation").

"Not" alone is no reason: "I did **not** authorize this" is itself the accusation. A first version that left out every denial lost 25 real entries to remove 6 useless ones.

### What the table may not know

- **Names.** Words that are mostly written with a capital inside a sentence are left out, so it cannot learn that a certain bank is often accused.
- **Groups of people.** The 220 strongest weights on the accusing side were read, and all weights of 0.4 or more were searched for words about groups. Two were found: "him" (+0.78) and "she" (+0.40). These and about 70 similar words (sex, origin, religion, age, disability) are now left out. A test keeps it so.

One thing remains: the letter groups come from all words, and a group like `<sh` stands in "she" too.

### Result, with the finished program

NTNRT itself ran on the 479 judged complaints, each with a table that had not learned from it:

| | Rules alone | **With the table** | Goal |
|---|---|---|---|
| Missed, both judges | 31.1% | **18.4%** | 20% or less |
| Missed, second judge (the old main figure) | 38.8% | **24.7%** | |
| Useless entries | 45.5% | **48.3%** | 50% or less |
| Entries per report | 0.42 | **0.81** | 1 or fewer |
| More time per report | | **1 to 2 ms** | 5 ms or less |
| Sentences changed | | **0** (tested) | 0 |

**These are not the final figures.** The three reasons of section 14 still hold. The filters and the length were also chosen on these same complaints. A result a few points worse on new text would be no surprise, and then a goal could be missed.

### Doubts for step 3

On the 26 sample stories of this project, which are about police, work and housing, the table adds **two entries, and both are useless**: "I think the sign is **hidden** behind a tree" and "Officer Lopez never **touched** me". Two are too few to judge by, but they point at the risk of section 10: the table knows banks. They were left as they are, because repairing two known examples would hide the problem. Step 3 decides with other stories whether the table stays switched on.

### Two mistakes on the way

- The first table was made while NTNRT gave no report at all, because two imports were missing. The script printed "missed 100%" for the rules alone, which gave it away. Now the script stops when NTNRT gives no report.
- The first version needed 5.7 ms for 220 words. It now needs 1.3 ms for the same sums, and a test compares both ways.

## 16. Step 3: measured on new text

**Fixed before anybody read:**

- **A: 240 new complaints** ([`sample3.json`](../../data/judging/sample3.json)). All 2,901 that were read before are left out.
- **B: all 134 invented stories** of `data/eval/step4/` ([`stories.json`](../../data/judging/stories.json)), about the police, work, housing and more. No accusation rule and no weight was made from them. The author of the rules has seen them before, when names and labels were tested.
- **First judge:** as in both tests before, the AI that writes NTNRT. **Second judge:** a fresh AI model of **another kind** than the one that made the marks the table learned from. It is a smaller model, and knows nothing about NTNRT. Both get the same instruction; for B only its first line is changed.
- **Order:** the marks of the first judge are committed before those of the second are opened. NTNRT runs after that, once for each code: `618e938` (with the table) and `f6f9b66` (before it).
- **What decides:** the goals of section 8 for A. For B, the table **stays on** if it finds accusations that the rules miss, and if at most half of all entries are useless, or no larger share than with the rules alone. Otherwise it is switched off.
- **If a goal of A is missed,** the milestone is not reached, and the project owner decides whether the table stays.

### Result: the goals are reached

**A, 240 new complaints.** Both codes ran once, on the same marks:

| | Rules alone | **With the table** | Range | Goal | |
|---|---|---|---|---|---|
| **Missed, passages both judges marked** | 64 of 206 = 31% | **35 of 206 = 17%** | 12 to 23% | 20% or less | reached |
| **Useless entries** | 33 of 94 = 35% | **87 of 195 = 45%** | 38 to 52% | 50% or less | reached |
| **Entries per report** | 0.39 | **0.81** | | 1 or fewer | reached |
| **More time per report** | | **4.3 ms** | | 5 ms or less | reached |
| **Sentences changed** | | **0 of 3,731** (A and B) | | 0 | reached |
| Missed, second judge alone (the old main figure) | 104 of 265 = 39% | **64 of 265 = 24%** | 19 to 30% | | |
| Missed, first judge alone | 93 of 239 = 39% | **58 of 239 = 24%** | 19 to 30% | | |
| Missed, marked by either judge | 134 of 302 = 44% | **88 of 302 = 29%** | 24 to 35% | | |

"Missed" means: no "allegedly" and no entry under PLEASE CHECK.

**B, 134 invented stories** about the police, work, housing, shops and doctors:

| | Rules alone | **With the table** |
|---|---|---|
| Missed, both judges | 46 of 248 = 19% | **41 of 248 = 17%** |
| Missed, second judge | 50 of 257 = 19% | **45 of 257 = 18%** |
| Useless entries | 28 of 70 = 40% | **40 of 94 = 43%** |
| Entries per report | 0.52 | **0.70** |

**The table stays on.** By the rule above it had to find accusations that the rules miss (it does), with at most half of all entries useless (43%).

### What the figures do not say

- **The ranges are wide.** 17% is the measured value. The true one can lie between 12 and 23%, so it may be above the goal.
- **About 1 accusation in 4 still passes without a sign** if a single judge decides, and 17% of the clear ones. A person must still read the narrative.
- **Outside banking the table helps little.** On B it added 24 entries, 12 of them useful. On A it added 101, 47 of them useful, and it cut the misses almost in half; on B by a tenth. The doubt of section 15 was right in part: it does no great harm there, but it knows the words of banks and debt collectors.
- **What B still misses** are often plain acts and words that bank customers rarely use: "slumlord", "quack", "covering for", "complicit", "grabbed", "punched", "shoved", "broke into".
- **Useless entries of the table on B** are mostly words that mean something else there: "a **middle-aged** woman", "I wouldn't **break** OSHA rules", "without a **noise violation warrant**", "Krall called me a **liar**".
- **The judges are AI models,** and the first one also writes NTNRT and had seen the stories of B before, in another test. The judges agree on 97% of the sentences of A (kappa 0.80) and on 98% of B (kappa 0.91). No person has checked their marks.
- **Nobody has measured other kinds of real text.** The stories of B are invented, and clearer than real ones.

### How the reading went

- First judge: 239 marks in A and 297 in B. Second judge: 265 and 257. The first judge's marks were committed before the second's were opened.
- The second judge opened only its instruction and the texts, read each file in full, and used scripts only afterwards, to check that every mark fits one place.
- **Cost:** about 334,000 tokens for the second judge, and 128 and 204 seconds for its two readings, which ran at the same time.
- **Time:** reports of A take 145 to 170 ms on this machine. The table's own sums take 1.1 ms of that (at most 3.1). With the table on, a whole report takes 4.3 ms longer on average, median 3.6. Single reports scatter widely (one in 20 by 19 ms or more), and a first run, disturbed by another program, gave 4.7 ms. Step 2 found 1 to 2 ms. So the goal is reached, but with little to spare.

### What follows

Nothing more is planned here. By decision 4 of section 12, no new attempt with small changes follows a miss, and there is no miss to repair. If other kinds of text become important, for example police reports, the way is known: marks on such texts, and the same script. That would be a new milestone.

[linear]: https://arxiv.org/abs/2211.02563
[linear2]: https://arxiv.org/pdf/2306.07111
[distil]: https://arxiv.org/html/2406.17633v1
[risk]: https://arxiv.org/html/2504.15432v1
[rudin]: https://arxiv.org/abs/1811.10154
[iaa]: https://ebooks.iospress.nl/pdf/doi/10.3233/978-1-61499-830-3-298
[blame]: https://ar5iv.arxiv.org/html/1904.10637
[m2v]: https://github.com/MinishLab/model2vec
