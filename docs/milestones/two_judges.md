# Two judges: how step 4 is measured

| | |
|---|---|
| **Status** | Fixed on 2026-12-24, before anybody read the sample |
| **Belongs to** | [Quality milestone](quality_milestone.md), step 4 |
| **Second judge** | The project owner |
| **First judge** | Claude, which also wrote the rules of NTNRT |
| **Code that is scored** | `ntnrt/` and `factualreport/` at commit `bad157b` |

## Why

Until now one judge chose the passages, wrote the fixes and scored them. On text that had been read before, 16 of 198 accusations (8%) were neither marked nor listed. On new text it will be more. This is the test that counts.

## Order of work

1. This page, the instruction, the scoring script and the numbers of the drawn complaints are committed. **Nobody has read the sample yet.**
2. The first judge reads and hands in `judge_a.json`. It holds positions, no text. The time of the commit shows that it came first.
3. The second judge reads separately, without seeing that file or anything NTNRT says about these texts.
4. The script runs once. Its output is published, whatever it is.

## The sample

- 240 complaints from the [archive of the US consumer bureau][cfpb] (December 2011 to April 2018), drawn at random with a fixed seed: 80 to 350 words, in the first person, no repeats, none read before.
- Only their numbers are in [`sample.json`](../../data/judging/sample.json). The texts stay out of the repository.
- They are in random order. **The second judge may stop at any point:** what is finished from the start is still a random sample, only smaller. Nobody sees a result before that.

## The instruction

Both judges use the same one: [`instruction.html`](../../data/judging/instruction.html). It follows the rules written for the earlier samples, so the figures can be compared.

## What is counted

| Figure | How |
|---|---|
| **Main figure:** accusations neither marked nor listed | Of the passages the **second** judge marked, because that person did not write the rules. The goal is 15% or less |
| The same for the first judge, for passages both marked, and for passages either marked | Published next to it |
| Useless entries under PLEASE CHECK | Entries that touch no passage of either judge. The goal is 1 in 3 or fewer |
| Agreement | By sentence, as a percentage and as Cohen's kappa, with all four counts. By passage, the share that the other judge marked too |

A passage counts as marked or listed if NTNRT did so with at least one of its words. All shares come with a 95% range (Wilson).

## Limits, known in advance

- The first judge knows the word lists of NTNRT and may see what NTNRT sees. That is why the second judge's figure is the main one.
- The first judge is an AI, not a second person as the plan had meant. Only one human reads the sample.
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
