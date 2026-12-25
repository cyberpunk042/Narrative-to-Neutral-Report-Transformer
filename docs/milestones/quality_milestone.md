# Report quality milestone: accusations first

| | |
|---|---|
| **Status** | **Closed on 2026-12-25 with two goals missed** ([closing](#closing-2026-12-25)). All four steps are done. Approved by the project owner on 2026-12-24, with the four recommendations of [11](#11-decisions) ("Approve and start step 1"). [Lifecycle](../PROJECT_GOVERNANCE_AND_PLANNING.md#7-document-lifecycle) |
| **Progress** | 4 of 4: results of [step 1](#step-1-whose-words-result), [step 2](#step-2-no-silence-result), [step 3](#step-3-one-honest-list-result) and [step 4](#step-4-two-judges-result) |
| **Asked for** | "Write quality milestone" (project owner, 2026-12-24) |
| **Created** | 2026-12-24 |
| **Stage** | NTNRT, the language part (1 of 3). The Engine only gets what follows from it |
| **Follows** | [Engine milestone 2, honest limits](engine_milestone_2.md), complete, version 0.4.0 |
| **Bound by** | [`SCOPE_AND_ETHICS.md`](../SCOPE_AND_ETHICS.md) |

**Contents:** [1 Purpose](#1-purpose) · [2 Where we start](#2-where-we-start) · [3 Scope](#3-scope) · [4 Non-goals](#4-non-goals) · [5 Design](#5-design) · [6 Plan](#6-plan) · [7 Ethics](#7-ethical-considerations) · [8 Risks](#8-risks) · [9 Done means](#9-what-done-means) · [10 Reasons to abandon](#10-reasons-to-abandon-it) · [11 Decisions](#11-decisions) · [12 How it was measured](#12-how-it-was-measured) · [13 Sources](#13-sources)

---

## 1. Purpose

A reader must be able to tell what the reporter accuses somebody of from what the report itself says. Today that fails in two places: in the narrative, and, more often, **in the sections printed above it**.

This milestone:

1. shows every accusation as the reporter's, in every section;
2. names the accusing words it could not attribute, instead of letting them pass in silence;
3. says plainly which sentences gave no event;
4. has a second person judge the result.

## 2. Where we start

Measured on 0.4.0, 2026-12-24 (method and limits: [12](#12-how-it-was-measured)). All examples are invented.

### 2.1 The same report marks an accusation and states it

For "Officer Smith lied to me about the ticket", one report prints all of these:

| Section | What it says |
|---|---|
| Neutralized narrative | Officer Smith **allegedly** lied to me about the ticket. |
| Reconstructed timeline | Officer Smith **lied** to me about the ticket |
| Narrative excerpts | Officer Smith **lied** to me about the ticket |
| Events (actor unresolved) | ❌ Officer Smith **lied** to me about the ticket. *Issues: accusation:lie* |

Of 198 accusing passages in real complaints:

| In the neutralized narrative | Passages | Of these, also printed unmarked in a section above it |
|---|---|---|
| Marked as the narrator's claim | 117 | **69** |
| Listed under PLEASE CHECK | 44 | 24 |
| Neither | 37 | 17 |
| **Total** | **198** | **110 (56%)** |

- 90 of the 198 stand in the timeline. Its note says "In the order the Reporter tells them", but nothing marks the words as the reporter's.
- Sections that do say whose words they show (denials, reported claims, quotes, original wording and others) are not counted.
- A few stand under OBSERVED EVENTS: "Reporter received several **harassing** phone calls from the bank." [STATE 5.7](../STATE_OF_NTNRT.md#57-accusations) says "An accusation is never an observed event". For an accusing word that only describes a thing, that is not true.

**This was not known before.** Earlier rounds measured the narrative only. The published figure of "about 1 in 4" is right for the narrative and too kind to the whole report.

### 2.2 Accusations that pass in silence

| Accusing passages in the narrative | Neither marked nor listed | Likely range (95%) |
|---|---|---|
| Fourth sample, when it was new | 27 of 98 (28%) | 20–37% |
| Sample of the model test, when it was new | 10 of 35 (29%) | 16–45% |
| All three samples with today's code, text already seen | 37 of 198 (19%) | not independent |

**On new text, expect about 28%.** The 37 that remain:

| Reason | Invented example |
|---|---|
| The offence is a noun in passing | "I sent them evidence of **fraud**." |
| It stands in a request, a denial or a rule | "A landlord may not send **illegal** bills." |
| Misspelled or broken by the source | "he was **dishonnest**", "she **bul lied** me" |
| The reporter already says it is an opinion | "I feel this is **unfair**." |
| No word in the lists | "They have **dirty hands**." |

Most of these words **are** in NTNRT's word lists. NTNRT sees the word, decides that the sentence is not a clear accusation, and says nothing.

A quick trial listed every such word that was left as written. **It caught 23 of the 37.** It also added 193 entries over 310 narratives, twice the 92 there today, and some were useless: comparing spellings by one letter also listed "flight" and "career". So the idea works, but not in its crude form.

### 2.3 Acts that are in no list of events

| | |
|---|---|
| Acts written down by hand in four real samples | 941 |
| Under observed events, or events with an unclear person | 649 |
| **In neither** | **292 (31%)**. On new text, about 35% ([STATE 5.15](../STATE_OF_NTNRT.md#515-the-events-that-were-still-missing)) |
| Of these, the sentence is printed in another section | 267 of 292 |

So the act is rarely lost from the report. It is **not recognized as an event**, and the report says so badly:

- NARRATIVE EXCERPTS and EVENTS (ACTOR UNRESOLVED) hold **the same sentences: 597 of 597** in 210 real reports. All of them also stand in the timeline, so the reader gets each one three times.
- 189 of those 210 reports print internal codes such as `accusation:lie`.
- "Could not be validated" and ❌ read as if the reporter had done something wrong. In fact NTNRT did not understand the sentence.

Two earlier rounds of rules gained 4 to 5 acts in 100. A model with more than ten times the work gained about 6 in 100. Neither is worth repeating.

### 2.4 Nobody else has judged it

One judge chose the passages, wrote the fixes and scored them. Nobody knows how far a second person would agree.

## 3. Scope

| | In this milestone |
|---|---|
| **A** | Every section shows an accusation as the reporter's |
| **B** | An accusing word that is left as written is listed under PLEASE CHECK |
| **C** | One plain list of the sentences that gave no event, instead of two |
| **D** | A new sample, judged by two people |

## 4. Non-goals

- **No larger model and no AI step.** "the goal is not to consume the earth, on the contrary, OPTIMIZE" (project owner).
- **No new round of event rules.** 2.3 shows why.
- **No decision about who is right.** NTNRT marks whose claim it is, never whether it is true.
- **No stronger rewriting.** B lists words. It does not change them.
- Languages other than English, and the platform.

## 5. Design

### A. Whose words

The rule: **a section shows either the neutral wording or the reporter's exact words in quotation marks. Never the reporter's words as the report's own.**

| Section | Today | Proposed |
|---|---|---|
| Timeline | Reporter's words, bare | The neutral wording, the same as in the narrative |
| Sentences without an event (see C) | Reporter's words, bare | Reporter's exact words, in quotation marks |
| Said with a reservation, claims from a source | Reporter's words, bare | Reporter's exact words, in quotation marks |
| Observed events | "harassing phone calls" | "allegedly harassing phone calls", as in the narrative |

This follows the project owner's rule for loaded words: "something better, we keep the rules but we keep the original words too, we do it structured". It also follows police guidance to put exact words in quotation marks ([IACP][iacp]).

**"Allegedly" gets one line of explanation** at the top of the report: *"Allegedly" means: the Reporter says so. It expresses neither doubt nor confirmation.* Guides for journalists and investigators warn that the word can sound like doubt, above all about victims of sexual violence ([CDC][cdc], [Poynter][poynter], [Westminster College][west]), and some prefer to name who says it ([BuzzFeed News][bf]). See decision 2.

### B. No silence

After the narrative is finished, one last look: is there still a word from the accusation lists that is neither marked nor listed? If so, it goes under PLEASE CHECK.

| Case | What happens |
|---|---|
| "evidence of fraud", "an apology for harassment" | Listed |
| "I feel this is unfair" | Listed as *the Reporter's opinion* |
| Reporter's own denial or admission; somebody else's words | Not listed: the report already says whose they are |
| Names, departments, laws ("the Fraud Department") | Not listed |
| Weak words ("wrong", "rude") | Not listed |
| Misspelling | Listed only if it is no English word and one letter away from a strong accusing word |

It reuses the parse that exists, so it should cost almost nothing. The same word in the same report is listed once, with a count, to keep the list short.

### C. One honest list

The two identical sections become one in the printed report:

> **SENTENCES WITHOUT A LISTED EVENT**
> NTNRT did not find a clear event in these sentences. They may contain one. Please read them.

- Plain reasons instead of codes: "contains an accusation", "unclear who acted", "not a full sentence".
- The report states how many sentences are in the list.
- In the JSON, both old sections stay, so no program breaks. Removing them would need format 2.0.

### D. Two judges

1. New public bank complaints are drawn at random and locked, and the code is committed first.
2. Two people mark the accusing passages **separately**, from the same one-page instruction, before NTNRT runs.
3. Their agreement is published, as a percentage and as [Cohen's kappa][kappa], with every disagreement counted. There is no pass mark: [fixed thresholds for kappa are disputed][survey].
4. NTNRT runs once. That result is published, whatever it is.

About **200 passages** are needed. With 200, a result of 15% means "between 11% and 21%". With 35, it would mean almost nothing.

## 6. Plan

Each step is its own pull request and leaves `main` working. **After each step I stop and report.**

| Step | Work | Proof |
|---|---|---|
| **1** | A: whose words, in every section | A test over all example narratives: no accusing word that the narrative marks is printed bare elsewhere. The 110 of 2.1 counted again. Narrative text unchanged |
| **2** | B: no silence | The 37 of 2.2 counted again. Every new entry in the 310 narratives read, and useless ones counted. Speed measured |
| **3** | C: one honest list | No sentence lost: each of the 597 is still printed. No internal code in any printed report. JSON still readable by the old format's tests |
| **4** | D: new sample, two judges | Both lists locked before the run. Result, agreement and ranges in `STATE_OF_NTNRT.md` |

**Stop point: after step 1.** It repairs the largest fault. If the milestone ended there, the report would no longer contradict itself.

Steps 1 and 3 change the printed report on purpose, so the saved golden reports change. Each change is read before it is accepted. Steps 1 and 2 may add optional fields to the result format; it would then become 1.3.

### Step 1, whose words: result

| | Before | Now |
|---|---|---|
| Accusations that the narrative marks, printed bare in another section | 69 of 117 | **0** |
| Of all 198 passages, printed bare outside the narrative | 110 | 33: words that the narrative does not mark either. That is step 2 |
| Accusing words under OBSERVED EVENTS, though the narrative marks them | 5 passages | **0** |
| Narrative text, in 522 reports | | Unchanged |
| Time per report | | No measurable change |

- **The count needed two corrections by hand.** The search still named two passages. In one, "allegedly" stands right before the word. In the other, the narrative itself does not mark the word, because the source broke the sentence ("to scam m e").
- **Timeline.** Neutral wording. In the JSON, `sentence` holds the original where the wording changed (format **1.3**).
- **Exact words** stand in quotation marks. They are now really exact: the last clean-up of the page used to edit them, for example "received a cancel" to "received an cancel".
- **"Started harassing me"** is no longer an observed event: the act itself is the accusation. 2 of the 210 real reports lose such a line (3 lines); the sentences stay in the timeline and among the exact words.
- **Not repaired:** that same clean-up still makes small slips in the timeline ("an utility bill"). It did so before this step.
- **The recorded AI answers** in `data/eval/tape.json` belong to the old wording of the reports. They must be recorded again with the real model; a test says so.

### Step 2, no silence: result

Two sets of real narratives: the 310 of [2.2](#22-accusations-that-pass-in-silence), and 327 others that were read less while working.

| | Before | Now |
|---|---|---|
| Accusations neither marked nor listed, of 198 | 37 (19%) | **16 (8%)** |
| Entries under PLEASE CHECK, 310 narratives | 92 | 121 (29 new) |
| Entries under PLEASE CHECK, the other 327 | 102 | 127 (25 new) |
| New entries that accuse nobody, by my reading | | about 7 of 54 (**1 in 8**) |
| Reports whose narrative or another section changed, of 522 | | **0**. Only PLEASE CHECK differs |
| Time per report, against the time before the Engine | +1.6% | **6 to 8% less** (two runs) |

- **The 8% of accusations is not the result.** I had read these passages before, so on new text it will be higher. Only step 4 can tell whether the goal of 15% is met.
- **The new entries were counted, not all entries.** The older rules add their own useless ones (about 8 of 40, counted earlier). Step 4 counts all.
- **Opinions** ("I feel this is unfair") are listed as *Reporter's opinion*.
- **Misspellings** ("corrrupt", "dishonnest") are listed only if the language model's own word list does not have the word. Words with fewer than six letters are left out: they have too many neighbours.
- **A word that comes back** is printed once, with the count and the first sentence. The JSON keeps every use.
- **Why it got faster:** the long word lists now run only if the text contains the first word of an entry. The result is the same on all 637 narratives. The older rules gain from it too.
- **"Dissipated" left the list.** Both times it turned up, it was a smell or a noise.
- **Still silent,** among the 16: words in no list ("berated", "unclean hands"), broken words ("fo rced"), "unauthorized charges", and what somebody else said or asked for ("an apology for harassing me").

### Step 3, one honest list: result

Counted over 886 texts: 637 real narratives and the project's own test stories.

| | Before | Now |
|---|---|---|
| Lists of the same sentences in the printed report | 2 | **1** |
| Sentences without a listed event, printed in full | 953 of 2,083 | **2,083 of 2,083** |
| Reports that print an internal code | 641 | **0** |
| Lines of all reports together | 86,293 | 77,118 (11% fewer) |
| Time per report, against the time before the Engine | | about 7% less, as after step 2 |

- **The old lists also cut.** They stopped at five sentences per reason and at ten in all, and shortened long ones. The plan had missed that. Now nothing is cut.
- **The reasons say what is true.** The plan proposed "unclear who acted". That would be wrong for "We removed the bottle", where the reader knows it well. So there are four reasons: *NTNRT did not recognize who did what*, *does not say who is meant*, *contains an accusation or a judgment*, *not a full sentence*.
- **JSON.** Both sections stay, with the same sentences. The `note` of `unresolved_events` still has the code; the `note` of `excerpts` now has the plain reason. Both follow the order of the narrative.
- **Quotes without a speaker** no longer print a code either.
- **Found on the way: the list is not complete.** 653 of 6,267 real sentences (10%) are in no section except the narrative, because NTNRT never took them for an event. Most tell of no act ("I have a credit card"), some do ("She is rude and hangs up"). This was so before, and nobody had counted it. The printed list now says that it is not complete. Whether to list these sentences too is a decision for the project owner. **Since 2026-12-25 they are listed** ([events milestone](events_milestone.md#step-1-nothing-is-silent-result)).

### Step 4, two judges: result

240 new complaints, read by two AI models. No human judged them, by decision of the project owner. Method, all figures and limits: [two judges](two_judges.md).

| | Goal | Result |
|---|---|---|
| Accusations neither marked nor listed, on new text | 15% or less | **40%** (105 of 264, range 34 to 46%). **Missed** |
| The same, only passages that both judges marked | | 33% (65 of 195) |
| The same, for the version before this milestone | | 44% and 39% |
| Entries under PLEASE CHECK that accuse nobody | at most 33% | **43%** (44 of 103). **Missed** |
| Agreement of the judges | published | 97% of the sentences, kappa 0.83 |

- **Steps 1 and 3 hold.** They change how the report is written, not which words it knows.
- **Step 2 did not carry over to new text.** Its 8% was measured on sentences that the fixes were made from.
- **The definition is clear enough:** the judges agree well, so the reason to abandon in [10](#10-reasons-to-abandon-it) does not apply.
- **Longer word lists are not the way.** Half of what is missed has no accusing word in it.
- **Measured again on 2026-12-25** with a new sample, after more words and idioms were added: 39%, the same with and without them ([two judges again](two_judges_again.md)).

### Closing (2026-12-25)

The project owner closed this milestone after the [accusation milestone](accusation_milestone.md), which took up its open question with another method. Both goals stay missed:

| | Goal | At the end of step 4 | Today, on other new text |
|---|---|---|---|
| Accusations neither marked nor listed | 15% or less | 40% | **24%** (64 of 265, range 19 to 30%). **Missed** |
| Entries under PLEASE CHECK that accuse nobody | at most 33% | 43% | **45%** (87 of 195). **Missed** |

- **The accusation milestone reached its own goals, which are not these.** It counts the passages that both judges marked (17% missed, goal 20%), and allows half of the entries to be useless.
- **One decision was left open:** about 10% of real sentences were in no section except the narrative ([step 3](#step-3-one-honest-list-result)). The [events milestone](events_milestone.md#step-1-nothing-is-silent-result) settled it: they are listed.

## 7. Ethical considerations

| Question | Answer |
|---|---|
| Who can be harmed today? | A person accused by name, if the report's own voice repeats the accusation |
| Can the fix harm the reporter? | Yes, if marking looks like doubt. So the explanation line, exact words in quotation marks, and "I was raped" stays as written |
| Does anything get hidden? | No. The reporter's words stay in the report, now shown as theirs |
| Whose texts are read? | Complaints that people agreed to publish. The US consumer bureau [removes personal details, but says a risk remains][cfpb], and people can withdraw. So samples stay on one machine and no new sentence from them goes into the repository |
| And the police complaints? | Not used for the second judge. They name real people in painful situations |

## 8. Risks

| Risk | Answer |
|---|---|
| PLEASE CHECK gets so long that nobody reads it | A limit in [9](#9-what-done-means). Words that turn out useless are taken out |
| "Allegedly" everywhere reads badly | The timeline only repeats what the narrative already says. No new "allegedly" is invented |
| The fixes fit only the sentences already read | It happened before (17% on seen text, 28% on new). So only step 4 counts as the result |
| The second judge is not independent | That person sees neither my list nor NTNRT's output |
| A program relies on the wording of the timeline | The changelog says so. The section and its fields stay |

## 9. What "done" means

| | Start | Goal | Reached |
|---|---|---|---|
| Accusations printed bare outside the narrative, though the narrative marks them | 69 of 117 | **0** | Yes |
| Accusations neither marked nor listed, on **new** text | about 28% | **15% or less** | **No: 40%** |
| Entries under PLEASE CHECK that accuse nobody | about 8 of 40 | **at most 1 in 3** | **No: 43%** |
| Sentences printed twice as "excerpt" and "unresolved" | 597 of 597 | **0** | Yes |
| Reports with internal codes | 189 of 210 | **0** | Yes |
| Judges | 1 | **2**, with their agreement published | Yes, but both are AI |
| Time per report | | At most 5% more | Yes: 6 to 8% less |

**15% is a goal, not a promise.** The trial suggests about 7% on text already seen, and new text is always worse. If step 4 gives 20%, the document will say 20%.

Not a goal: fewer missing acts. The report will say better what it did not recognize, but it will not recognize more.

## 10. Reasons to abandon it

- Step 1 cannot be done without changing what a sentence says.
- In step 2, more than half of the new entries are useless even after cleaning the list.
- The two judges disagree so often that "accusing passage" has no clear meaning. Then the definition must be repaired before any percentage is published again.

## 11. Decisions

| # | Question | Recommendation |
|---|---|---|
| **1** | What should the timeline show: the neutral wording, or the reporter's words in quotation marks? | **Neutral wording.** It is a list of what happened when, and must not contradict the narrative. The original words remain under ORIGINAL WORDING and in the JSON |
| **2** | Keep "allegedly", or write "the Reporter states that …"? | **Keep it, and explain it once** at the top. Rebuilding whole sentences with a small model would break some of them |
| **3** | Who is the second judge? | **You, or somebody you choose.** About 200 passages, so probably several hours of reading. A smaller sample is possible, with a wider range. It is needed only in step 4 |
| **4** | Merge the two identical sections in the printed report now, and leave the JSON as it is? | **Yes** |

## 12. How it was measured

- **Accusations.** 198 passages from three samples of public bank complaints (65, 98 and 35), written down before NTNRT ran on them. For 2.1, each printed section was searched for the passage. A passage with "allegedly" or "alleged" inside it does not match, so it counts as marked.
- **Limits of 2.1.** The search is automatic. Which sections "say whose words they show" is a judgment: with fewer sections excused, the figure is higher. 21 of the 198 passages are ones the reporter already presents as an opinion.
- **The trial in 2.2** was a throwaway script. It compared words per report, not per place, so 23 of 37 is the best case.
- **Acts.** 941 acts from four samples (245, 278, 200 and 218), counted automatically by key words. Earlier rounds corrected the counts by reading; this one did not.
- **Repeated sections.** 210 real reports, comparing the text of the entries.
- **Ranges** are 95% Wilson intervals. They cover chance only, not a judge's errors.
- **All of this text has been read before**, except where the table says "when it was new".
- One judge, and bank complaints and incident reports only.

## 13. Sources

The web sources were read as search summaries, not in full, except the project's own documents.

- Project: [`STATE_OF_NTNRT.md`](../STATE_OF_NTNRT.md) 5.7, 5.13, 5.15, 5.16, 6.2, 6.3 · [`REAL_NARRATIVES_REVIEW.md`](../REAL_NARRATIVES_REVIEW.md)
- "Alleged" and attribution: [CDC media guide on sexual violence][cdc] · [Poynter][poynter] · [BuzzFeed News crime guidelines][bf] · [Westminster College, report writing][west]
- Exact words in quotation marks: [International Association of Chiefs of Police, sexual assault card][iacp]
- Agreement between judges: [Artstein and Poesio 2008][kappa] · [survey, 2026][survey]
- Published complaints and personal details: [Consumer Financial Protection Bureau][cfpb]

[cdc]: https://cdc.gov/sexual-violence/media/pdf/sv/SV-MediaGuide-508.pdf
[bf]: https://www.aol.com/news/crime-reporting-guidelines-buzzfeed-news-200203395.html
[poynter]: https://poynter.org/?p=13827
[west]: https://www.westminster.edu/campus/services/title-ix/pdf/report-writing-ac.pdf
[iacp]: https://ok.gov/dac/documents/10.%20IACP%20Sexual%20Assault%20Card.pdf
[kappa]: https://repository.essex.ac.uk/5548/
[survey]: https://aclanthology.org/2026.aacl-long.27.pdf
[cfpb]: https://files.consumerfinance.gov/f/201503_cfpb_disclosure-of-consumer-complaint-narrative-data.pdf
