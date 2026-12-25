# Two judges again: do the new accusation rules help on new text?

| | |
|---|---|
| **Status** | Plan fixed on 2026-12-25, before anybody read the sample |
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

## Limits, known in advance

Those of the [first test](two_judges.md#limits-known-in-advance). Above all: both judges are AI models, and no human reads the sample.

[50]: https://github.com/cyberpunk042/Narrative-to-Neutral-Report-Transformer/pull/50
[54]: https://github.com/cyberpunk042/Narrative-to-Neutral-Report-Transformer/pull/54
