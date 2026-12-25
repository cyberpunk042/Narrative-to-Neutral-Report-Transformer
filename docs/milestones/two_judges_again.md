# Two judges again: do the new accusation rules help on new text?

| | |
|---|---|
| **Result** | **No. 39% neither marked nor listed, with the new rules and without them.** The goal was 15%. [Details](#result) |
| **Status** | Done on 2026-12-25. The plan was fixed before anybody read the sample |
| **Asked for** | By the project owner on 2026-12-25: "Score it here" |
| **Method** | The one of the [first test](two_judges.md): same instruction, same count, same goals. Only the differences are written here |
| **First judge** | Claude, which also wrote most rules of NTNRT |
| **Second judge** | A different AI model of the same maker, in a fresh session that knows nothing of NTNRT |
| **Code that is scored** | `ntnrt/` and `factualreport/` at commit `1269070` |

## Why

In the first test, 40% of the accusations on new text were neither marked nor listed. Since then more words ([#50][50]) and a structural method ([#54][54]) were added. They were made from the first sample, so only a new one can tell whether they help.

## Order of work

1. This page and the script are committed. Nobody has read the sample.
2. Both judges read separately. The first judge's file is committed before the second judge's marks are opened.
3. The script runs once for each of two versions of the code. The output is published, whatever it is.

## Goals, unchanged

- **Main figure:** of the passages the second judge marked, at most **15%** neither marked nor listed.
- **PLEASE CHECK:** at most **1 in 3** entries that neither judge marked.

## What is different from the first test

- **The old code is scored too, on the same marks.** This is planned from the start. Commit `bad157b`, which gave the 40%, shows what the new rules changed. Comparing 40% with the new figure alone would mix the rules with the luck of the sample.
- **239 complaints count, not 240.** The sample leaves out the first sample, but not the 502 complaints read before that. One of those, number 2888941, was drawn again. Both judges read it, but it is not scored.
- **The script turns the second judge's lines into positions** (`parts`, `collect`). Last time a script outside the repository did it. On the marks of the first test it gives the same `judge_b.json`, and the score gives all the published numbers again.

## Result

One run for each version, on 2026-12-25, after both files were committed. 239 complaints.

| Neither marked nor listed | Old code (`bad157b`) | **New code** (`1269070`) | 95% range |
|---|---|---|---|
| **Second judge (main figure)** | 90 of 233 = 39% | **90 of 233 = 39%** | 33 to 45% |
| First judge | 60 of 191 = 31% | 60 of 191 = 31% | 25 to 38% |
| Both judges | 55 of 185 = 30% | 55 of 185 = 30% | 24 to 37% |
| Either judge | 97 of 241 = 40% | 97 of 241 = 40% | 34 to 47% |

With the new code, 95 of the second judge's 233 passages are marked and 48 listed. The old code gives the same two numbers.

| Figure | Old code | New code | Goal |
|---|---|---|---|
| PLEASE CHECK entries that neither judge marked | 46 of 96 (48%) | **48 of 98 (49%**, range 39 to 59%) | 33%: **missed** |

| Agreement | Result |
|---|---|
| By sentence | 98%, kappa 0.85 (both yes 161, both no 1,969, only second 44, only first 7) |
| Passages of the first judge that the second marked too | 183 of 191 (96%) |
| Passages of the second judge that the first marked too | 185 of 233 (79%) |

**The new rules changed nothing on new text.** Not one passage of either judge got another result. They added two entries to PLEASE CHECK, and neither judge marked those.

**The first figure is confirmed.** 40% on the first sample, 39% on this one: about 4 in 10 accusations on new text pass without a sign.

### Looked at afterwards

These figures were not planned. They explain the result and do not replace it.

**Is the comparison right?** Such equal numbers could mean that the same code ran twice. It did not: the two versions differ in PLEASE CHECK. As a check, both ran on the first sample too, from which the new rules were made. There they catch 2 of 264 passages more (105 missed before, 103 now). So these rules are very narrow, even on the text they come from.

**What was missed,** of the 55 passages both judges marked, by the first judge's reading:

| Kind | Passages | Invented example |
|---|---|---|
| An ordinary accusing word in a place or a form the rules do not expect | 23 | "I feel they cheated and tricked me" |
| Acting without consent or permission | 13 | "I never agreed to that", "without asking me" |
| Phrases without an accusing word | 19 | "they strung me along" |

About 10 of the 55 stand behind words like "I feel" or "I find". The instruction counts opinions as accusations.

### What follows

- **More words and more idioms will not reach the goal.** Two attempts have now been measured on new text: 44% to 40%, then no change.
- **Consent is the only group with one common meaning.** "Somebody acted, and I had not agreed" can be described by its structure, not by a list of phrases. If a rule caught all of it, the 30% for both judges would fall to about 23%. That is still far from 15%.
- **This sample is used up.** The next attempt needs a new one, and should be scored against this version in the same way.

## Limits, known in advance

Those of the [first test](two_judges.md#limits-known-in-advance). Above all: both judges are AI models, and no human reads the sample.

[50]: https://github.com/cyberpunk042/Narrative-to-Neutral-Report-Transformer/pull/50
[54]: https://github.com/cyberpunk042/Narrative-to-Neutral-Report-Transformer/pull/54
