# Two judges: how step 4 is measured

| | |
|---|---|
| **Result** | **Goal missed: 40% neither marked nor listed, the goal was 15%.** [Details](#result) |
| **Status** | Fixed on 2026-12-24, before anybody read the sample. [Changed once](#the-one-change-the-second-judge-is-an-ai), the same day, before the second judge read it and before any score |
| **Belongs to** | [Quality milestone](quality_milestone.md), step 4 |
| **Second judge** | A different AI model of the same maker, in a fresh session that knows nothing of NTNRT. First planned: the project owner |
| **First judge** | Claude, which also wrote the rules of NTNRT |
| **Code that is scored** | `ntnrt/` and `factualreport/` at commit `bad157b` |

## Why

Until now one judge chose the passages, wrote the fixes and scored them. On text that had been read before, 16 of 198 accusations (8%) were neither marked nor listed. On new text it will be more. This is the test that counts.

## Order of work

1. This page, the instruction, the scoring script and the numbers of the drawn complaints are committed. **Nobody has read the sample yet.**
2. The first judge reads and hands in `judge_a.json`. It holds positions, no text. The time of the commit shows that it came first.
3. The second judge reads separately, without seeing that file or anything NTNRT says about these texts.
4. The script runs once. Its output is published, whatever it is.

## The one change: the second judge is an AI

The project owner decided it on 2026-12-24: "if we do work in this project its with AI". What was done to keep the second judge separate:

- a different model from the first judge, started without this project's history;
- it gets the instruction and the 240 texts, and nothing else: not the first judge's marks, not the rules or the output of NTNRT, not the purpose of the test;
- it reads **once**, and its marks are used as they are. Only a phrase that cannot be found in the text goes back to it, without a comment on the judgement.

**What is lost:** no human reads this sample. Two AI models of one maker can share the same blind spots, so their agreement may look better than that of two people. The result must be read as "judged by two AI readers", never as "checked by a person".

## The sample

- 240 complaints from the [archive of the US consumer bureau][cfpb] (December 2011 to April 2018), drawn at random with a fixed seed: 80 to 350 words, in the first person, no repeats, none read before.
- Only their numbers are in [`sample.json`](../../data/judging/sample.json). The texts stay out of the repository.
- They are in random order. **The second judge may stop at any point:** what is finished from the start is still a random sample, only smaller. Nobody sees a result before that.

## The instruction

Both judges use the same one: [`instruction.html`](../../data/judging/instruction.html). It follows the rules written for the earlier samples, so the figures can be compared.

## What is counted

| Figure | How |
|---|---|
| **Main figure:** accusations neither marked nor listed | Of the passages the **second** judge marked, because that judge did not write the rules. The goal is 15% or less |
| The same for the first judge, for passages both marked, and for passages either marked | Published next to it |
| Useless entries under PLEASE CHECK | Entries that touch no passage of either judge. The goal is 1 in 3 or fewer |
| Agreement | By sentence, as a percentage and as Cohen's kappa, with all four counts. By passage, the share that the other judge marked too |

A passage counts as marked or listed if NTNRT did so with at least one of its words. All shares come with a 95% range (Wilson).

## Result

One run, on 2026-12-24, after both files were committed. 240 complaints. "Neither" means that the reader of the report gets no sign that this is an accusation.

| Passages marked by | Total | Marked | Listed | **Neither** | 95% range |
|---|---|---|---|---|---|
| **Second judge (main figure)** | 264 | 108 | 51 | **105 (40%)** | 34 to 46% |
| First judge | 203 | 88 | 47 | 68 (33%) | 27 to 40% |
| Both judges | 195 | 85 | 45 | 65 (33%) | 27 to 40% |
| Either judge | 271 | 110 | 54 | 107 (39%) | 34 to 45% |

| Figure | Result | Goal |
|---|---|---|
| Useless entries under PLEASE CHECK | 44 of 103 (43%, range 34 to 52%) | 33%: **missed** |
| Agreement by sentence | 97%, kappa 0.83 (both yes 177, both no 2,006, only second 58, only first 5) | none set |
| Passages of the first judge that the second marked too | 196 of 203 (97%) | |
| Passages of the second judge that the first marked too | 195 of 264 (74%) | |

**The goal is missed whoever judges.** Even the lowest end of the kindest range is 27%.

### Looked at afterwards

These figures were not planned. They explain the result and do not replace it.

**Did the milestone help?** The version from before it, on the same marks:

| Neither marked nor listed | Before | Now |
|---|---|---|
| Second judge | 117 (44%) | 105 (40%) |
| Both judges | 76 (39%) | 65 (33%) |
| Text that had been read before (step 2) | 19% | 8% |

It helped a little. **On text already read the misses fell by more than half, on new text by a tenth.** The fixes had learned the sentences they were made from.

**What was missed,** of the 65 passages both judges marked, by the first judge's reading:

- **About half are ordinary accusing words** in a form or a place the rules do not expect: "harassed", "forced", "bullying", "lying", "unauthorized", "fictitious", "scheme", "cheated".
- **The other half are phrases** with no accusing word in them, such as "set me up to fail", "swept it under the rug" or "not licensed". No word list will ever hold them all.

**The second judge marked more than the instruction asked for,** for example what an unknown thief did, or plain bad conduct. This raises its figure. The 33% for passages that both judges marked does not have this problem.

**Useless entries** are often words like "rude", "want" and "know", and offences by unknown people.

### What follows

Adding the missed words would again only repair sentences that have been read. This sample is used up too: it can no longer measure anything new. The next attempt needs another method and another new sample.

## Limits, known in advance

- The first judge knows the word lists of NTNRT and may see what NTNRT sees. That is why the second judge's figure is the main one.
- Both judges are AI models. No human reads the sample ([why, and what is lost](#the-one-change-the-second-judge-is-an-ai)).
- The ranges cover chance only, and treat each passage as independent, though one complaint can hold several.
- Only complaints about banks and debt collectors, in English.
- "At least one word" is generous for long passages.

## Repeat it

The archive is `CCDB_Export_1_December_2011_through_April_2018` from the page linked above.

```bash
python scripts/two_judges.py page ARCHIVE.zip judge.html
```

```bash
python scripts/two_judges.py score ARCHIVE.zip data/judging/judge_a.json data/judging/judge_b.json
```

[cfpb]: https://www.consumerfinance.gov/foia-requests/foia-electronic-reading-room/cfpb-consumer-complaint-database-narratives-archive/
