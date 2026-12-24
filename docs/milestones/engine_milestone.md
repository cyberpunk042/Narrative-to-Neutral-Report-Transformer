# FactualReport Engine: Milestone 1, the boundary

| | |
|---|---|
| **Status** | **Active.** Approved by the project owner on 2026-12-24 ("Approve and start step 1"). [Lifecycle](../PROJECT_GOVERNANCE_AND_PLANNING.md#7-document-lifecycle) |
| **Progress** | Steps 1 to 4 done. The project owner chose to go on after the stop point ("Continue with step 4"). **All six steps are done** |
| **Next** | [Milestone 2, honest limits](engine_milestone_2.md), a draft |
| **Created** | 2026-12-24 |
| **Stage** | 2 of 3: NTNRT → **FactualReport Engine** → FactualReport Platform |
| **Defined by** | [`future/FactualReport.md`](../future/FactualReport.md) §3 |
| **Bound by** | [`SCOPE_AND_ETHICS.md`](../SCOPE_AND_ETHICS.md), [`LLM_VS_NLP_POSITIONING.md`](../../LLM_VS_NLP_POSITIONING.md) |

**Contents:** [1 Purpose](#1-purpose) · [2 The three stages](#2-the-three-stages) · [3 Where we start](#3-where-we-start) · [4 Scope](#4-scope) · [5 Non-goals](#5-non-goals) · [6 Design](#6-design) · [7 Ethics](#7-ethical-considerations) · [8 Technical constraints](#8-technical-constraints) · [9 Plan](#9-plan) · [10 Done means](#10-what-done-means) · [11 Risks](#11-risks) · [12 Reasons to abandon](#12-reasons-to-abandon-it) · [13 Decisions](#13-decisions) · [14 How it was measured](#14-how-section-3-was-measured) · [15 Sources](#15-sources)

---

## 1. Purpose

NTNRT turns one narrative into one neutral report. Another program cannot yet rely on it: there is no working entry point, some settings are shared between requests, and a result does not say which rules produced it.

`FactualReport.md` names the layer that fixes this:

> The Engine wraps NTNRT and adds structure, guarantees, and extensibility.

> The Engine exists to be embedded, reused, and integrated.
>
> It is intentionally boring — and therefore viable.

This milestone builds the smallest version of that layer that keeps its promises: **one way in, one result format, and a record of how each report was made.** The project could reasonably stop here.

## 2. The three stages

| | NTNRT | FactualReport Engine | FactualReport Platform |
|---|---|---|---|
| **Question it answers** | What does this narrative claim, in neutral form? | How was this report made, and can a program rely on it? | How does a person use it? |
| **Owns** | Language: parsing, rules, sections, wording | Requests, options, result format, versions, run record, adapters | Screens, submission, storage, accounts |
| **Knows about** | Nothing above it | NTNRT | The Engine only |
| **Stores narratives** | Never | Never | Only if a later, separate decision allows it |
| **Status** | Works; pre-alpha checklist not ticked | This document | Optional. "The platform is not the asset." |

**The rule that keeps them apart: imports point one way only.** Platform → Engine → NTNRT, never back. A test enforces it.

The `ntnrt` command (`ntnrt/cli`) sits in NTNRT's folder but is a *user* of the Engine, like the web page. It stays there so that existing installations and `python -m ntnrt.cli.main` keep working. Nothing else in `ntnrt` may import it.

## 3. Where we start

Measured on `main` at `e356b08`, 2026-12-24, **before step 1**, with the 26 test narratives ([method](#14-how-section-3-was-measured)).

### 3.1 What already holds

| Property | Result |
|---|---|
| Same narrative twice gives the same report text, within one run of the program | 26 of 26 |
| The structured output is the same too, apart from random ids and timings | 26 of 26 |
| Four requests at once, same profile, give the right report | 78 of 78 |

> **Correction.** The first version of this document called reports fully repeatable. That was only tested within one run. Between two *starts* of the program, 8 of 312 outputs listed "OTHER ITEMS" in a different order. Step 1 fixed it.

### 3.2 What does not hold

| # | Finding | Evidence |
|---|---|---|
| 1 | **The package's own `transform()` always fails** | `ntnrt.core.engine.transform("…")` returns `PIPELINE_NOT_FOUND`: nothing registers a pipeline outside the command-line program |
| 2 | **Requests can get each other's rules** | With two profiles in use at once, **17 of 156** reports were wrong and nothing reported an error. `set_default_profile()` changes one setting for the whole process |
| 3 | **"Rephrase" is a process-wide switch** | `NTNRT_USE_LLM` is set and removed in `os.environ` by `web/server.py` and set by the command line |
| 4 | **A result does not name its rules** | Neither output has the profile or a ruleset version, so two reports cannot be compared fairly |
| 5 | **Two result formats, two version numbers** | `TransformResult` (`0.1.0`) and `StructuredOutput` (`1.0`) |
| 6 | **Metadata disappears** | What a caller puts in `TransformRequest.metadata` is not in the result, and the same field carries internal options (`ai_review`, `selection_mode`) |
| 7 | **Ids are random** | 24 `uuid4` calls, so two identical runs cannot be compared byte by byte |
| 8 | **The setup lives in the command-line program** | The web server, stress runner, scripts and examples import it from `ntnrt.cli.main` |
| 9 | **An unused domain system** | Nothing outside `ntnrt/domain` imports it; only the policy profiles are used |
| 10 | **The rules are read from disk again for every web request** | About 100 ms each time, almost as long as making a report |

Step 1 fixed 1, 3, 6, 8 and 10. Step 2 fixed 2. Step 3 fixed 4 and 7. Step 4 fixed 5. Step 6 fixed 9.

Finding 2 does not affect today's web page, which always uses one profile. It would affect any program that serves two domains.

### 3.3 The Engine's responsibilities today

| Responsibility (`FactualReport.md` §3.2) | Today | This milestone |
|---|---|---|
| Pipeline orchestration | Partly | ✔ |
| Schema enforcement | Partly | ✔ |
| Versioning and audit trails | Partly | ✔ |
| Metadata enrichment | Barely | ✔ carried, not interpreted |
| Domain adapters | Police only | Interface only |
| Confidence and ambiguity annotation | Fields exist; their reliability has not been measured | Later |
| Jurisdiction and context tagging | Jurisdiction missing | Carried as a label only |

## 4. Scope

1. **One entry point.** Text and options in, a report out. The command line, web page, scripts and tests all use it.
2. **Options belong to the request.** Profile, output mode, clean report, rephrasing and AI review are typed fields. Nothing is switched for the whole process.
3. **One versioned result format**, published as a JSON Schema file.
4. **A run record** in every result: which versions, rules and options made it, and whether an AI model took part.
5. **Caller metadata** that comes back unchanged and never affects the report.
6. **An adapter interface** for domains, with police as the first and only adapter.

## 5. Non-goals

The Engine explicitly avoids "Verdicts", "Enforcement", "Escalation logic" and "Authority claims". Also not in this milestone:

- No server, accounts, storage or public input. That is Platform.
- No comparison of several reports. `SCOPE_AND_ETHICS.md` §2 forbids aggregating narratives "into profiles or patterns", so this needs its own analysis document first.
- No new language rules, and no better reports. Missed events and accusations stated as fact remain NTNRT's work.
- No second domain. An interface designed from one example is a guess; the second domain will test it.
- No legal meaning attached to a jurisdiction.
- No rewrite in Rust. See [8](#8-technical-constraints).

## 6. Design

Names and fields below are the proposal. Each may change in review, not silently in code.

### 6.1 Using it

```python
from factualreport import Engine, Options

engine = Engine()
report = engine.run(
    "Officer Smith grabbed my arm.",
    Options(profile="law_enforcement", clean_report=True),
    metadata={"case": "A-17"},
)
report.text      # the neutral report
report.record    # how it was made
report.to_json() # follows the published schema
```

### 6.2 Request

| Field | Meaning | Default |
|---|---|---|
| `text` | The narrative | required |
| `options.profile` | Which rules to use | `law_enforcement` |
| `options.mode` | `report`, `structured` or `raw` | `report` |
| `options.clean_report` | Leave out names and other identifiers | off |
| `options.selection` | Which events the report shows | `strict` |
| `options.rephrase` | Smooth the wording with a small local model | not set: `NTNRT_USE_LLM` decides, and it is off |
| `options.ai_review` | Let a model finish the wording: off, auto, claude, openai, ollama | off |
| `options.ai_review_model` | Which model | the provider's default |
| `metadata` | The caller's own labels | empty |

An unknown option or profile is an error, never a silent default.

### 6.3 Result

| Part | Content |
|---|---|
| `status` | `success`, `partial`, `refused` or `error`, as in NTNRT |
| `text` | The report |
| `sections` | The sections of the report as data: an id, and items with their text and what belongs to it. **Changed in step 4:** the plan was "today's structured output" ([why](#step-4-as-built)) |
| `diagnostics` | What a reader should check |
| `record` | [6.4](#64-the-run-record) |
| `metadata` | Exactly what the caller sent |

**Version rule for the format:** adding an optional field raises the minor number. Removing, renaming or retyping a field, or changing its meaning, raises the major number. New section ids and diagnostic codes count as additions. Consumers must ignore fields they do not know. A test compares the code with the published schema file, so the format cannot change unnoticed.

### 6.4 The run record

It answers the question in `LLM_VS_NLP_POSITIONING.md`: "Could an external auditor reconstruct the transformation logic without trusting the model?"

| Field | Why |
|---|---|
| Engine, NTNRT and format versions | The code may differ |
| Fingerprint of the program files, word lists included | Version numbers change rarely, the code changes daily |
| Profile, and a fingerprint of the loaded rules | Rules change more often than versions do |
| spaCy and language model versions | They decide how sentences are read |
| All options, including defaults | Defaults may change later |
| Fingerprint of the input as processed | Shows two reports came from the same text |
| Models asked to write ("Rephrase", AI review): provider, model, what came of it, and whether it runs on this computer | A reader must know who wrote the wording. "ollama" can be a server elsewhere |
| Steps that ran | Shows whether anything was skipped |

The record **does not contain the narrative**, a user name, or an address. For a clean report the fingerprint is taken from the cleaned text, never the original: somebody who can guess an original could otherwise confirm it.

The roles follow the W3C provenance model: the narrative and the report are *entities*, the run is an *activity*, the software is an *agent*. We borrow the vocabulary, not the full standard.

### 6.5 Where AI sits

"LLM → Candidate Generator. Engine → Validator & Gatekeeper."

- The rules' report is always made first and is complete without a model.
- Both steps that use a writing model, AI review and "Rephrase", move from inside NTNRT to the Engine, as optional steps after the report. `completion_guard` moves with them, and checks both: today it checks only AI review.
- After that, NTNRT contains no model that writes text. This resolves the conflict with `SCOPE_AND_ETHICS.md` §4 in [13](#13-decisions).

### 6.6 Domain adapter

An adapter supplies a name, a rules profile and a version. It may not change the result format, skip the clean report, or turn on AI. The unused `ntnrt/domain` code was removed in step 6.

## 7. Ethical considerations

| Risk | Safeguard |
|---|---|
| A tidy record makes a report look *verified* | The record says how a report was made, never that it is true. No score, seal or word such as "certified" |
| The record leaks what a clean report removed | No original text or fingerprint of it; tested with narratives full of names |
| Caller metadata carries a name into a clean report | Returned to the caller unchanged, but documented as the caller's responsibility, and never printed in the report text |
| Easier embedding means easier misuse | `SCOPE_AND_ETHICS.md` §10 applies unchanged. The Engine offers no function that ranks, scores or compares people |
| Report leaves the computer | Only when AI review is on and its provider is not on this computer. The record names the provider |

## 8. Technical constraints

- **Python, in this repository.** A report takes about 119 ms: spaCy 52%, rule matching 17%, the rest 31% (26 test narratives). If all code except spaCy took no time, a report would be less than twice as fast, and no equal English parser was found for Rust. Revisit if the Engine must run without Python, in a browser, or at very large volume.
- **No new heavy dependency.** The owner's rule: "the goal is not to consume the earth, on the contrary, OPTIMIZE".
- **Reports must not change.** Every step is a move, not an improvement. A wording change found on the way is fixed in NTNRT, in its own pull request.
- **Python 3.11 or later, on Linux and Windows**, with strict type checking, as today.

## 9. Plan

Each step is one pull request, leaves everything working, and can be the last one.

| Step | Work | Proof |
|---|---|---|
| **1. Entry point** ✔ | Move the pipeline setup out of `ntnrt.cli`; add the `factualreport` package; move the command line, web page, scripts and tests onto it; make `ntnrt.core.engine.transform()` work | All reports identical before and after; the import-direction test |
| **2. Options per request** ✔ | Remove the process-wide profile. (Typed options and a per-request "Rephrase" came with step 1) | The mixed-profile test: no wrong report, was 17 of 156 |
| **3. Run record** ✔ | [6.4](#64-the-run-record), and stable ids | Two identical runs give identical JSON, apart from the request id and times |
| **4. Result format 1.0** ✔ | One format, JSON Schema file, compatibility test | An old saved result still loads |
| **5. AI steps to the Engine** ✔ | [6.5](#65-where-ai-sits) | The safety-check tests pass unchanged; NTNRT runs without any writing model |
| **6. Adapter interface** ✔ | [6.6](#66-domain-adapter) | Police rules load through it; one domain system remains |

**Step 1, as built (2026-12-24)**

| Check | Result |
|---|---|
| 210 real complaints, read only locally | All identical |
| 26 test narratives × 3 pipelines × 2 profiles × clean report on and off | 304 of 312 identical; 8 differ only in the order of "OTHER ITEMS", which is now fixed |
| Two starts of the program give the same output | 312 of 312, and 210 of 210 real complaints |
| Command line, 12 combinations of options, against the old version | All identical |
| A web request with a short narrative | 29 ms, was 133 ms |

One change in behaviour: the web page reads the rules once. After editing a rule file, restart it.

**Step 2, as built (2026-12-24)**

The profile is part of the request (`TransformRequest.profile`), and every pass asks for the rules of *its* request. `set_default_profile()` is gone: there is no "current profile" left to mix up. The memory of parsed sentences was shared too, and each finished request emptied it for all others; now every report has its own.

| Check | Result |
|---|---|
| Mixed profiles, four at once, in random order | 0 wrong of 260; the version before gave 16 |
| A report with other rules made between every two steps of a report | Neither changes. A permanent test, which fails on the version before |
| Reports compared with the version before | 312 of 312, and 210 of 210 real complaints |
| Web request | 30 ms, unchanged |

**Still shared:** logging. With two web requests at the same moment, each may show log lines of the other (found by reading the code, not measured). Reports are not affected, and the page only listens on the user's own computer. It must be solved before any Platform serves several people.

**Step 3, as built (2026-12-24)**

`report.record` answers "how was this made?". It is also in the output of `--format structured` and of the web API. Ids now count from 1 in each report (`ent_0001`) instead of being random.

| Check | Result |
|---|---|
| All data identical after a new start of the program, apart from the request id and times | 312 of 312, and 210 of 210 real complaints |
| Report text compared with step 2 | All identical |
| Cost of the record | Under 1 ms per report |
| Processor time per report, steps 1 to 3 together | 129.6 ms, was 127.1 ms: 1.9% slower. Both versions took turns, best of 9 rounds, 26 narratives |

**What the record cannot do**

- It does not prove anything: whoever can change a report can change its record. That would need signatures, which are not planned.
- A fingerprint of a *normal* report's narrative lets somebody who already has the exact text confirm it. For a clean report it is taken from the cleaned text only.
- A writing model may answer differently each time, so a report it finished can be explained but not repeated.
- The web page does not show the record yet; it is only in the data.

**Stop point after step 3.** The Engine is then already usable and honest. Decide there whether steps 4 to 6 are still worth doing.

### Step 4, as built

(2026-12-24)

`report.to_json()`, or `--format result` on the command line, gives the report in format 1.0. The schema is `factualreport/schema/result-1.0.json`; the rules for changing it are in `factualreport/result.py`.

**The plan was changed.** It said to publish today's structured output. That data contradicts the report:

| Narrative | Report, OBSERVED EVENTS | Old structured data, `observed_events` |
|---|---|---|
| "Officer Hanson brutally grabbed my arm." | Officer Hanson grabbed Reporter's arm. | … **brutally** grabbed my arm. |
| "He said I pushed him." | not there; it is a reported claim | **listed as observed** |

It also holds numbers that look like measurements and are not: `confidence` is 0.5 for 210 of 243 statements. Section 7 promises "No score".

So each section of the report now notes its data in the same call that prints it, and the two clean-up passes edit both. The old data stays for the web page and for debugging (`report.content`, `--format structured`), without any promise. Its contradiction is **not** fixed.

| Check | Result |
|---|---|
| Report text compared with step 3 | 312 of 312, and 210 of 210 real complaints, identical |
| All data identical after a new start of the program | 312 of 312, and 210 of 210 |
| Items of the 210 real reports whose words are not in the report as printed | 130 of 6,991, all because the report shortens a long line; the data has it in full |
| Processor time per report against the version before the Engine | 1.7% and 2.3% slower in two measurements |
| Size, average of the 26 narratives | 10 KB; the old structured data has 30 KB |

**Where data and report differ on purpose**

- The report shortens long lines and long lists. The data does not.
- If a model reworded the report, that wording is only in `text`. The sections are always the rules' own.
- In `raw` mode there are no sections.

**What format 1.0 promises: the shape, not the quality.** The pre-alpha checklist in [`road_to_pre_alpha.md`](road_to_pre_alpha.md) was reviewed first, as decision 2 asks. It stays unticked:

| Checklist | Position |
|---|---|
| Observations, claims, interpretations and uncertainties labeled | Yes, as sections. But about 1 act in 3 in real narratives is in no list, and about 1 accusation in 4 passes as fact |
| No new facts, ambiguity kept, transformations transparent | Tested, and they pass; earlier rounds with real texts still found single errors |
| LLM-off still works | Yes, it is the default |
| Human review test passes | **Not done.** Nobody but the author of the fixes has judged reports |

A program must not treat a missing item as "it did not happen", nor an observed event as verified.

### Step 5, as built

(2026-12-24)

AI review, "Rephrase" and the check moved to `factualreport/ai`. They run after NTNRT's report is complete. NTNRT contains no model that writes text, and a test keeps it so.

**Four faults fixed by the move.** All concern reports with a model switched on:

| Before | Now |
|---|---|
| "Rephrase" had only a weak check: a sentence that lost its "not" could pass | It goes through the same check as AI review, sentence by sentence |
| "Rephrase" dropped the sections "Original wording" and "Please check" | Only the narrative changes |
| The clean-up pass edited a model's text *after* the check | Nothing touches it after the check |
| A model that failed during "Rephrase" was only mentioned in the log | The report and the record say so |

| Check | Result |
|---|---|
| Reports without a model compared with step 3 | 312 of 312, and 210 of 210 real complaints, identical |
| Safety-check tests | Same assertions; only the import and call lines changed |

**Not tested:** a real model. All tests use stand-ins. The strict check may refuse most of what the small "Rephrase" model writes; the rules' sentence then stays.

### Step 6, as built

(2026-12-24)

An adapter is **one rules file** with a name, a version and rules. `factualreport/adapters.py` shows an example.

```python
from factualreport import Engine, Options, load_adapter
Engine().run(text, Options(profile=load_adapter("housing.yaml")))
```

- **Police is the first adapter** and loads the same way. Its file now says `extends: standard` instead of repeating the standard list.
- **An adapter only adds.** It cannot leave out or switch off a standard rule, change the format, skip the clean report or turn on AI: there is no field for it.
- **A faulty file is refused at once,** with the rule and the reason. Before, a rule that could not be read was skipped with a line on the screen.
- **The record** names the adapter, its version and a fingerprint of its rules, never the path of the file.

**`ntnrt/domain` was removed, not used.** It was a second set of rules that nothing loaded, and some of them change facts: "thug" became "officer", "cover-up" became "disputed process", and "intentionally" was deleted. It remains in the Git history.

| Check | Result |
|---|---|
| Built-in rules before and after | Identical, all 200 |
| Report text compared with step 3 | 312 of 312, and 210 of 210 real complaints, identical |
| Processor time per report against the version before the Engine, all six steps | 3.7% slower (128.5 → 133.3 ms); limit 5% |

**Limits**

- **An adapter changes words, not understanding.** Knowledge about police also sits in NTNRT's own code: 41 of its Python files mention officers or police. A real second field will need work there, and will show whether this interface is right.
- An adapter is trusted input. A rule can replace any word by any other, and a high priority can win against a standard rule. Test it like code.
- Two built-in patterns (`cf_conjunction_start`, `cf_verb_start`) have never worked. They were left as they are, because repairing them can change reports.

## 10. What "done" means

- [x] A program can make a report with one import and one call, without the command-line code
- [x] Reports are identical to those from before the milestone, except for the corrected order of "OTHER ITEMS": 26 test narratives and 210 real complaints, read only locally
- [x] Mixed profiles, four at once: no wrong report
- [x] Two identical runs give identical JSON, apart from the request id and times
- [x] Every result names its versions, rules, options and AI use
- [x] The clean report's record contains no identifier from the original
- [x] The result follows the published schema, and a test fails if the format changes without a version change
- [x] NTNRT imports nothing from the Engine, and the Engine nothing from the web page
- [x] No slower than today by more than 5%
- [x] `SCOPE_AND_ETHICS.md` and the code no longer disagree ([13](#13-decisions))

## 11. Risks

| Risk | Kind | Response |
|---|---|---|
| **The Engine promises more than NTNRT delivers.** About 1 act in 3 is still missed, and about 1 accusation in 4 is stated as fact | Honesty | The Engine guarantees *process*, not completeness. Say so in its README and keep the measured limits linked |
| Moving code changes a report unnoticed | Technical | Compare all reports before and after every step |
| The format is fixed too early | Technical | It is step 4, after three steps of use |
| Two names for one project confuse people | Adoption | [Decision 1](#13-decisions) |
| Engine work delays better reports | Focus | The stop point after step 3 |

## 12. Reasons to abandon it

- Nobody embeds NTNRT, and the command line and web page remain its only users. Steps 1 and 2 would still be worth keeping, because they fix real faults.
- The human review of reports (pre-alpha checklist) shows that the reports themselves are not good enough. Then all effort belongs in NTNRT.
- The Engine starts to need verdicts, scores or storage to be useful. Then it is no longer this Engine.

## 13. Decisions

**Decided 2026-12-24:** the project owner approved all four recommendations.

| # | Question | Decision | Why |
|---|---|---|---|
| 1 | What is the package called? | `factualreport`, in this repository | It is the name in `FactualReport.md` §12, and it keeps the Engine visibly separate from NTNRT. A second repository would double the upkeep now |
| 2 | May the Engine start before NTNRT's pre-alpha checklist is ticked? | Yes, steps 1 to 3 | They fix faults and change no report. Step 4 publishes a promise, so review the checklist before it |
| 3 | `SCOPE_AND_ETHICS.md` §3 says NTNRT is not "A website", and there is a web page | Keep the rule. Call `web/` the Platform's local demo, which only listens on the user's own computer | "Demonstration UI" is a Platform role in `FactualReport.md` §3.3 |
| 4 | §4 says NTNRT must not "Use opaque or non-explainable models", and there are two optional AI steps (AI review, "Rephrase") | Keep the rule for NTNRT. Move both to the Engine, off by default, always checked and always recorded | The rules' report stays explainable on its own |

Decision 4 leaves one honest gap: NTNRT also reads grammar with spaCy, a small statistical model. It gives repeatable results and writes no text, but nobody can explain each of its decisions by hand. The wording of §4 should say so.

## 14. How section 3 was measured

- **Data:** the 26 invented narratives in `data/narratives/narratives.yaml`, default pipeline, no AI.
- **Repeatability:** each narrative was transformed twice in one run. For the structured output, ids were renumbered by first appearance and times removed before comparing.
- **Simultaneous requests:** four threads, three rounds, each request with its own `Engine` object, compared with reports made one at a time. Same profile: 26 × 3 = 78. Mixed `law_enforcement` and `standard`: 26 × 2 × 3 = 156. The two profiles give a different report for only 4 of the 26, so 17 visible errors understate how often the wrong rules were used. The number depends on timing and will vary between runs.
- **Time:** average of the 26, with the parse cache emptied, on a 4-core Linux container.

Step 2 made the mixing check a permanent test; step 3 did the same for repeatability.

## 15. Sources

- W3C, [PROV Model Primer](https://www.w3.org/TR/prov-primer/): entity, activity and agent, used in 6.4
- Hedera Guardian, [Version control and migration of schemas](https://guardian.hedera.com/guardian/standard-registry/schemas/best-practices-to-implement-schema/version-control-and-migration): major for removed, renamed or retyped fields, used in 6.3
- Confluent, [JSON Schema compatibility](https://docs.confluent.io/current/schema-registry/serdes-develop/serdes-json.html): optional and required additions are different changes, used in 6.3
- JSON Schema, [Object reference](https://json-schema.org/understanding-json-schema/reference/object): "By default any additional properties are allowed"

**Checked again for step 4.** The JSON Schema page was read in full. The others could not be opened from the development environment, so for them we still rely on search summaries. The one from Confluent says that adding an optional field is safe in both directions only if the schema allows unknown fields, so ours does.
