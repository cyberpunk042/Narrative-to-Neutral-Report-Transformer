# FactualReport Engine: Milestone 2, honest limits

| | |
|---|---|
| **Status** | **Complete** (2026-12-24). Approved by the project owner on 2026-12-24, with the four recommendations of [11](#11-decisions) ("Approve and start step 1"). [Lifecycle](../PROJECT_GOVERNANCE_AND_PLANNING.md#7-document-lifecycle) |
| **Progress** | **All three steps done.** Version 0.4.0 is [published](https://github.com/cyberpunk042/Narrative-to-Neutral-Report-Transformer/releases/tag/v0.4.0) as a pre-release |
| **Created** | 2026-12-24 |
| **Stage** | 2 of 3: NTNRT → **FactualReport Engine** → FactualReport Platform |
| **Follows** | [Milestone 1, the boundary](engine_milestone.md), complete |
| **Bound by** | [`SCOPE_AND_ETHICS.md`](../SCOPE_AND_ETHICS.md), [`future/FactualReport.md`](../future/FactualReport.md) §3.2 |

**Contents:** [1 Purpose](#1-purpose) · [2 Where we start](#2-where-we-start) · [3 Scope](#3-scope) · [4 Non-goals](#4-non-goals) · [5 Design](#5-design) · [6 Plan](#6-plan) · [7 Ethics](#7-ethical-considerations) · [8 Risks](#8-risks) · [9 Done means](#9-what-done-means) · [10 Reasons to abandon](#10-reasons-to-abandon-it) · [11 Decisions](#11-decisions) · [12 How it was measured](#12-how-it-was-measured) · [13 Sources](#13-sources)

---

## 1. Purpose

Milestone 1 made the Engine reliable: one call, one format, a record of every report. This milestone makes it **honest about what it cannot do**:

1. It says no to text it cannot read.
2. It says when the narrator was not sure.
3. Somebody else can install it and see at once whether it works.

## 2. Where we start

Measured on `main` at `f7f6542`, 2026-12-24 (method: [12](#12-how-it-was-measured)).

### 2.1 It accepts what it cannot read

NTNRT understands English only. Nothing checks that.

| Input | Result today |
|---|---|
| "El agente me empujó contra la pared y **me robó** la cartera." (the officer *robbed me* of my wallet) | `success`, "already neutral", and the event "… y **Reporter robó** la cartera" (the reporter *stole* the wallet) |
| "L'agent Tremblay m'a poussé. Je n'ai rien fait." | `success`, no events, a party called "Je n'ai rien" |
| An English narrative with one French sentence | `success`, a party called "Il m'a"; the French sentence is in no list of events, without a word about it |
| Random letters | `success`, a party called "lorem" |
| `None` / a number / bytes | An `error` result / a crash / a crash |
| 80,000 characters | 14 seconds and 500 MB. 5,000 take 0.6 seconds. There is no limit |

The first row is the worst fault known in this project: **it turns the victim into the thief and calls it a success.**

### 2.2 It notes uncertainty, but nobody can use it

`FactualReport.md` §3.2 makes "Confidence and ambiguity annotation" a task of the Engine. NTNRT already decides, for each event, whether the narrator states it, doubts it or only imagines it. The result shows that as an internal code, in a section with the wrong name:

```text
EVENTS (ACTOR UNRESOLVED)
  ❌ Maybe Officer Smith hit me
      Issues: not_asserted_uncertain:maybe
```

The actor *is* known; it is the event that is uncertain. In the 210 real complaints:

| | |
|---|---|
| Items that carry such a code | 1,100, in 195 of 210 reports |
| Of these, printed twice, in two sections | 973 |
| "I think he did it" and "she said he did it" | The same code, `reported` |
| Events listed as plainly stated, although their sentence holds words such as "I think" or "not sure" | At most 11 of 626. Not judged one by one: the word can belong to another part of the sentence |

Three sentence shapes are missed altogether and give a plain fact:

| Narrative | Listed as observed |
|---|---|
| "It **could have been** Officer Smith who pushed me." | Officer Smith pushed Reporter. |
| "**I'm not sure, but** Officer Smith took my phone." | Officer Smith took Reporter's phone. (And the same sentence stands under DENIALS) |
| "Officer Smith grabbed my arm. **At least I think that was the officer.**" | Officer Smith grabbed Reporter's arm. |

### 2.3 Nobody else can install it

- No version has ever been released, and there is no list of changes.
- After installing the package, every report fails: the language model is a separate download. The caller learns this only from the first report, as an `error` result.
- A program that uses the Engine gets **68 log lines per report** on its screen by default. (They did not contain words of the test narrative.)

## 3. Scope

1. **Input checks:** type, size and language, before anything is analyzed.
2. **Certainty as data and in plain words**, from what NTNRT already knows, plus the three missed shapes.
3. **A first release** that installs with one command and fails early if something is missing.

## 4. Non-goals

- **No translation and no second language.** Refusing is the feature.
- **No score.** Milestone 1 promised "No score", and it stays. Certainty means *how the narrator put it*, never how likely it is or whether the narrator can be believed.
- **No web service.** Nobody has asked for one, and it brings accounts, storage and exposure: Platform.
- **No other report quality work.** About 1 act in 3 is missed and about 1 accusation in 4 passes as fact. That is NTNRT's next work, **after this milestone and before real use**.
- **No jurisdiction field.** The caller's metadata carries it already, and a field of our own would suggest legal meaning.

## 5. Design

### 5.1 Input checks

| Input | Result |
|---|---|
| Not a text | `TypeError` in the caller's program, like a wrong option |
| Empty, or only spaces | `refused`, code `EMPTY_INPUT` (today `partial`) |
| Longer than 100,000 characters | `refused`, code `INPUT_TOO_LONG`. The limit can be changed per Engine |
| Clearly another language | `refused`, code `LANGUAGE_NOT_SUPPORTED`. The message names the language |
| The language cannot be determined ("No.", numbers) | A report, with the warning `LANGUAGE_UNCLEAR` |
| Mostly English, with a sentence in another language | A report. That sentence stays in the narrative word for word, is **not** analyzed, and is listed under NOT ANALYZED (ANOTHER LANGUAGE) |

`refused` already exists in format 1.0. A refused result has no text and no sections, so nobody can mistake it for a report. The check runs before NTNRT and applies to the command line and the web page too.

Quoted words ("he said *no me toques*") are kept as they are and do not count.

### 5.2 Which language check?

The project owner asked to consider Lingua: "maybe Lingua is still worth it". So both were measured on the same texts:

| | py3langid 0.4.0 | Lingua 2.2.0 |
|---|---|---|
| Installed size | **4.5 MB** | 292 MB (2.1.1: 96 MB) |
| Python 3.11, which we support | Yes | Only the older 2.1.1 |
| English refused by mistake: 500 public texts, 210 real complaints, 26 invented ones | **0** | **0** |
| Foreign texts refused, of 4,000 in 19 languages | **97.8%** | 95.5% |
| Foreign texts taken for English | **1** | 9 |
| Single English sentences refused by mistake, of 2,191 | 3 | **1** |
| Time per text | **0.1 ms** | 1.5 ms |

All at the same setting: refuse if the tool gives another language at least 0.5. The two tools do not calculate this number the same way. At every setting tried (0.3 to 0.9) py3langid refused more foreign texts and neither tool refused an English one.

**Recommendation: py3langid.** Lingua is good, but here it is not better, and it is 20 to 60 times larger. "the goal is not to consume the earth, on the contrary, OPTIMIZE". Lingua's strong point, very short text, did not show either: of 12 short English sentences it got 5 wrong and py3langid 2, although neither was sure enough to refuse any.

A list of common English words, with no new dependency at all, was tried first. It is too weak: to stop all 36 foreign samples it also refuses 102 of 2,191 English sentences.

The check will sit in one function, so that changing the tool later is a small job.

### 5.3 Certainty

*Built with two more values than planned here: see [step 2, as built](#step-2-as-built).*

Each item gets an optional field `certainty`. The values describe the *wording*:

| Value | Example |
|---|---|
| `uncertain` | "Maybe he hit me", "I'm not sure, but …" |
| `believed` | "I think he hit me" |
| `reported` | "She said he hit me" |
| `possible` | "He might have hit me", "If he had hit me" |
| `not_done` | "He tried to hit me" |
| `asked` | "Did he hit me?" |

No field means only that NTNRT recognized no reservation. **It does not mean the narrator is certain**, and the schema will say so. A new optional field makes the format 1.2; saved results of 1.0 and 1.1 still load.

Research on event factuality separates the same things: FactBank marks who says something, whether it is certain, probable or possible, and whether it is affirmed or denied. We leave out its *degrees*, because "probable" against "possible" looks like a score and people read it as one.

**In the report**, one section replaces the two that repeat each other:

```text
SAID WITH A RESERVATION
  The narrator does not state these as something that happened.

  Uncertain:
    • Maybe Officer Smith hit me
  Believed by the narrator:
    • I think Officer Smith hit me
```

This is the first intended change of report text in the Engine work, so it needed its own approval: [decision 3](#11-decisions).

### 5.4 Release

- **Version 0.4.0** for the whole package (the Engine's separate number, 0.1.0 today, goes away), with a `CHANGELOG.md`. Below 1.0, because the reports are pre-alpha. The *format* keeps its own number and its stronger promise.
- **Published on GitHub, not on PyPI.** Such a package can name the English model as a dependency by its address, so that one command installs everything. PyPI does not accept that. It would also show the project to many people before the reports are good enough.
- **`Engine()` fails at once** with a clear message if the model is missing, instead of returning an `error` for every report.
- **Quiet by default** when used from another program. The command line and web page keep their log.

## 6. Plan

Each step is one pull request, leaves everything working, and can be the last one.

| Step | Work | Proof |
|---|---|---|
| **1. Input checks** ✔ | [5.1](#51-input-checks), [5.2](#52-which-language-check) | Every row of 2.1 gives the result of 5.1. No English text refused: 210 real complaints, 26 invented narratives, 500 public texts. All English reports unchanged |
| **2. Certainty** ✔ | [5.3](#53-certainty) | The three missed shapes are no longer facts. No item is lost: each of the 1,100 is found again. No reservation is printed twice. All *other* sections unchanged, except for intended corrections, listed one by one |
| **3. Release 0.4.0** ✔ | [5.4](#54-release) | In a new, empty environment on Linux and Windows, one command installs it and the README example works. GitHub checks this on every release |

**Stop point after step 1.** It fixes the worst fault and is useful alone.

### Step 1, as built

(2026-12-24)

`factualreport/checks.py` refuses, `ntnrt/nlp/language.py` tells the language, and `ntnrt/passes/other_language.py` keeps single foreign sentences out of the analysis. The command line and the web page show the reason too.

| Check | Result |
|---|---|
| Every row of 2.1 | As designed in 5.1, for 13 foreign samples in three modes |
| English texts refused | 0 of 500 public texts, 0 of 210 real complaints, 0 of 26 invented narratives |
| Single English sentences taken for foreign | 0 of 5,601, about 2,000 of them from the project's own tests |
| Foreign texts refused | 97.5% of 4,000. Of the 101 others, 99 get the warning `LANGUAGE_UNCLEAR` and 2 pass without one |
| Invented sentences by people who learned English later, and sentences full of names | None refused |
| Report text compared with the version before | 312 of 312, and 210 of 210 real complaints, identical |
| Processor time per report | 1.7% slower than before this step |

**Changed from the plan**

- **A second opinion.** The project's own tests showed that py3langid is sometimes sure and wrong: it takes "The door was open." for Dutch and "Mark my words." for another language too. So its guess does not count if most of the words are in the English word list, unless it is at least 0.9 sure.
- **A section of its own** for foreign sentences. PLEASE CHECK is about judgments stated as facts, which is something else. A new section makes the format **1.1**.
- Beside a sentence that is surely Spanish, a likely Spanish one counts as Spanish too.

**Limits**

- A foreign sentence of one or two words, or part of an English sentence, is not noticed. "Pero yo no hice nada." alone gives only the warning.
- The invented second-language sentences are few. Real ones would be a better test.
- The language is guessed, so its name can be wrong (random letters "look like Latin"). The refusal does not depend on the name.

### Step 2, as built

(2026-12-24)

`ntnrt/nlp/factuality.py` decides how the narrator puts an event, and both the report and the data follow it. The report has the section SAID WITH A RESERVATION; the data has `certainty` (format **1.2**).

| Value | Heading in the report | Example |
|---|---|---|
| `uncertain` | UNCERTAIN | "Maybe he hit me", "I'm not sure, but he hit me" |
| `believed` | REPORTER'S BELIEF | "I think he hit me" |
| `reported` | SAID BY SOMEBODY, or the section REPORTED CLAIMS | "She said he hit me" |
| `possible` | POSSIBLE, CONDITIONAL OR EXPECTED | "He might hit me", "If he had hit me" |
| `intended` | WANTED, TRIED OR UNABLE TO | "He tried to hit me", "I could not breathe" |
| `denied` | SAID NOT TO HAVE HAPPENED, or the section DENIALS | "He did not hit me" |
| `asked` | ASKED | "Did he hit me?" |
| `unclear` | NOT CLEAR HOW IT IS MEANT | "I know he hit me", and parts of sentences that were not understood |

| Check | Result |
|---|---|
| The three missed shapes, and nine relatives | None is a fact any more. Doubt about something else ("I'm not sure why, but …") leaves the fact alone |
| Items of the two old sections found again | All 3,271 in the real complaints, all 736 in the reports of the invented narratives |
| Printed twice | None |
| Internal `not_asserted_…` codes left in a report | None |
| Other sections, 210 real complaints | All identical |
| Other sections, 312 reports of invented narratives | Identical, except for one correction in 8 of them (below) |
| Processor time per report | 2.5% slower than before the milestone, step 1 included |

**Intended corrections outside the new section**

1. "I believe she wanted to get rid of me because I had reported a problem" left REPORTED CLAIMS, which is for what *other people* said. It stood there only because it holds the word "reported".
2. "I'm not sure, but …" and "I'm not sure it was Smith." are no longer DENIALS: they deny nothing.

**Changed from the plan**

- **`not_done` became `intended` and `denied`.** "He used his baton to hit me" and "he tried to hit me" do not say that it was not done, so `not_done` would have claimed something the narrator did not say.
- **`unclear` is new.** "I know he hit me" is neither a belief nor somebody else's claim. Saying "reported" there would be wrong; saying nothing would hide the item.
- **"I could not breathe"** used to count as a possibility. It now counts as unable to.

**Limits**

- **`unclear` is large:** 184 of the 721 items listed in the real complaints. The parts depend on verbs such as "show", "realized" or "found", or the sentence was not understood. The report says so instead of guessing.
- **The real complaints hold none of the three shapes.** They are proved by invented sentences only.
- A doubt is noticed in the same sentence or in the one right after it, not later.
- Some items in REPORTED CLAIMS were never told by anybody ("I asked them to stop calling"). They were there before. Their `certainty` is `unclear`; the stricter rule was tried and also removed real claims.
- A belief can also stand under SOURCE-DERIVED INFORMATION, as before, with "I believe" in front of it.

### Step 3, as built

(2026-12-24. [Published](https://github.com/cyberpunk042/Narrative-to-Neutral-Report-Transformer/releases/tag/v0.4.0) as a pre-release.)

| Part | Now |
|---|---|
| Install | One command. The wheel (0.5 MB) names the English model by its address and checksum, so pip fetches exactly the tested file |
| `Engine()` without the model | Stops at once and says which command installs it. The command line says the same in one line |
| Log | None when used from another program. The command line and the web page keep theirs |
| Version | 0.4.0, held in one place. The Engine's own number is gone; `versions.engine` stays in the record, because the format promises it |
| Release | Pushing a tag builds the package, installs it in empty Linux and Windows environments, runs the README example there, and only then publishes. Pull requests that touch the packaging do all but the last |

| Check | Result |
|---|---|
| Wheel in a new, empty Linux environment | Installs with one command; README example and command line work |
| Same on Windows | Works, checked by GitHub |
| Installed from the public address in the README, after publishing | Works (Linux) |
| Processor time per report | 1.8% slower than before the milestone |
| Reports compared with step 2 | 522 of 522 identical |

**Found on the way**

- NTNRT did more than write 68 lines: importing it **replaced the calling program's own log settings**. A library should [leave them to the program](https://docs.python.org/3/howto/logging.html#configuring-logging-for-a-library). It does now.
- 13 modules went around NTNRT's logger, so "silent" could not silence them on its own.

**Limits**

- spaCy must be 3.8, because the model is made for it. A program that needs another version cannot use NTNRT beside it.
- The model is downloaded from GitHub during the install. Without internet, install it from a local file first.

## 7. Ethical considerations

| Risk | Safeguard |
|---|---|
| Refusing people who do not write English | A clear refusal does less harm than a wrong report that names them as the thief. The message says what the Engine can read, and never that the person made a mistake |
| English written by a second-language speaker is refused | Only a sure result refuses; doubt gives a warning. Tested in step 1 with a few invented sentences |
| `certainty` is read as credibility: "she said *maybe*, so she is lying" | Values name wording, there is no number and no total, and the text under the heading says what it means. `SCOPE_AND_ETHICS.md` §10 applies |
| An item without the field is read as certain | The schema and the README say that it is not |
| The foreign sentence of a clean report still holds names | Names inside a sentence that is not analyzed may be missed. In a clean report such a sentence is therefore **left out** and the report says so |

## 8. Risks

| Risk | Response |
|---|---|
| About 2 in 100 foreign texts still pass the check | They get the warning `LANGUAGE_UNCLEAR` whenever another language is the best guess. Documented as a limit, not hidden |
| Names look foreign: "Juan Carlos Rodriguez hit Jean-Pierre Tremblay." is not recognized as English | The tool is unsure there (0.2), so it does not refuse. It becomes a permanent test |
| Splitting `believed` from `reported` moves items between groups | Compare every item before and after |
| py3langid is looked after by few people | Exact version range, one function, and the fallback is known: Lingua |
| Milestone 2 delays better reports | Three small steps, and a stop point after the first |

## 9. What "done" means

- [x] The Spanish sentence of 2.1 is refused
- [x] No English text of the three test sets is refused
- [x] Wrong types and very long texts have a defined, tested result
- [x] A program can read from each item how the narrator put it, without internal codes
- [x] The three missed shapes no longer give a plain fact
- [x] Format 1.2 is published, and saved results of 1.0 and 1.1 still load
- [x] One command installs a released version on Linux and Windows, model included
- [x] No more than 5% slower than before the milestone

## 10. Reasons to abandon it

- The language check refuses real English narratives. Then it must only warn.
- Test readers take `certainty` for a judgment about the narrator. Then it leaves the report and stays in the data, or goes entirely.

## 11. Decisions

**Decided 2026-12-24:** the project owner approved all four recommendations.

| # | Question | Decision | Why |
|---|---|---|---|
| 1 | Refuse other languages, or only warn? | **Refuse** when the check is sure, warn when it is not | A warning above "the reporter stole the wallet" is not enough |
| 2 | py3langid or Lingua? | **py3langid** | At least as good on our task and 20 to 60 times smaller ([5.2](#52-which-language-check)) |
| 3 | May step 2 change the report text? | **Yes**, one section in place of two | 195 of 210 real reports show internal codes to readers today, mostly twice |
| 4 | Where to publish? | **GitHub release** | One command, model included, and no large audience before the reports are good enough |

## 12. How it was measured

- **Language tools:** the [language identification dataset](https://huggingface.co/datasets/papluca/language-identification) (test part: all 500 English texts and 4,000 others, picked at random with a fixed seed), used only locally because it names no license; the sentences of the 210 real complaints and the 26 invented narratives; and 36 foreign or nonsense samples written for this test. The public texts are product reviews and similar, not complaints, and cover 20 languages.
- **Real complaints:** read only locally. Only counts are given here; every example sentence is invented.
- **Doubtful words in stated events:** a list of 18 expressions, searched in the sentence of each event.
- **Size and time:** one run each, one short passage repeated, on a 4-core Linux container. 320,000 characters did not finish within a minute.

## 13. Sources

- [py3langid](https://pypi.org/project/py3langid/) (BSD-3-Clause) and [Lingua](https://github.com/pemistahl/lingua-py) (Apache-2.0): both installed and measured. Lingua's own benchmark ranks it above other tools; it covers more languages and other texts than ours
- Saurí and Pustejovsky, [FactBank](https://www.cs.brandeis.edu/~roser/pubs/sauriPustejovsky_lrec08_2.pdf): certain, probable, possible, and affirmed or denied, for each source. Known here from search summaries, not read in full
- [Microsoft Presidio, languages](https://microsoft.github.io/presidio/analyzer/languages): a comparable engine, English by default, where the caller names the language. Known here from search summaries. We detect it instead, because a person filling in a form does not call an API
- [spaCy, models](https://spacy.io/usage/models): a model can be installed from its address. That PyPI refuses such dependencies is general knowledge, to be confirmed in step 3
