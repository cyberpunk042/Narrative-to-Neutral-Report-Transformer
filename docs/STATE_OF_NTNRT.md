# The State of NTNRT

> **Date:** 2026-12-26 · **Version:** 0.11.0 (Pre-Alpha)
> This page says what NTNRT really does today, how that was checked, and what is still wrong.
> It is a point-in-time audit. Where an older document disagrees with it, trust this page, and trust the tests over both.

## Contents

1. [Summary](#1-summary)
2. [What NTNRT promises](#2-what-ntnrt-promises)
3. [What was broken](#3-what-was-broken)
4. [Why a green test suite did not show it](#4-why-a-green-test-suite-did-not-show-it)
5. [How it works now](#5-how-it-works-now)
6. [Known gaps](#6-known-gaps)
7. [Where the documents and the code disagree](#7-where-the-documents-and-the-code-disagree)
8. [What to do next](#8-what-to-do-next)
9. [Reproduce every number here](#9-reproduce-every-number-here)

---

## 1. Summary

NTNRT is a real, working, local pipeline: 30 passes run by default, on a typed intermediate representation, with YAML policy rules and no network calls unless the optional AI review is switched on. It is worth building on.

It was also breaking its most important promise. It could turn a **denial** into an **observed event**, turn an **accusation** into a **fact**, and credit quotes to **people who were not in the narrative**. Those cases are fixed and tested. Other gaps remain, and [section 6](#6-known-gaps) lists them.

| Question | Answer |
|---|---|
| Does it install and run? | Yes, once the spaCy model is installed. The README now includes that step. |
| Can it state something the narrator did not say? | **Yes.** On real narratives, between 1 and 6 of every 100 event lines were wrong (5.12, 5.14, 5.15). It depends on a statistical parser. |
| Does it find every event? | **No.** On real narratives it misses about 1 act in 3 (5.15), in police stories too (5.19). |
| Is the output fully neutral? | **No.** In new real bank complaints, about 1 accusation in 4 passes through without a warning (5.21). |
| Is it safe to file without review? | **No.** A person must compare the report with the original narrative. |

## 2. What NTNRT promises

The [road to pre-alpha](milestones/road_to_pre_alpha.md) puts it this way:

> NTNRT will produce a **neutral, structured representation** […] **Without adding information or resolving ambiguity.**

For someone describing an encounter with authority, this is the promise that matters. A report that is too emotional is a weak report. A report that says "Reporter hit Officer Smith" when the person wrote "I did **not** hit Officer Smith" can hurt them.

## 3. What was broken

All of these were observed by running the code as it stood at commit `c1860fd`.

### 3.1 The report said things the narrator did not

| Narrative | Before | Now |
|---|---|---|
| "I did not hit Officer Smith." | Observed event: *Reporter hit Officer Smith.* | Not an observed event |
| "Officer Smith […] shouted that I was resisting." (the README's own example) | Observed event: *Reporter resisted.* | Kept as **reported** speech, not an event |
| "The man attacked her." | *The man made physical contact with **me*** | *… with **her*** |
| "I tried to defend myself." | *I **appeared to** defend myself* | Unchanged |
| "The thug hit me." | *The **officer** hit me* | *The **individual** hit me* |
| "He tortured me for an hour." | *He **alleged** tortured me for **a** hour* | *He allegedly tortured me for an hour* |

### 3.2 It had learned one story by heart

The code contained the names from its own test narrative. With every person renamed, the report still attributed quotes to "Officer Jenkins", "Dr. Foster" and "Marcus Johnson", none of whom were in the text. Those names, the guesses built on them and the invented filler (such as "the incident") are gone. A test now runs the same story with a renamed cast.

### 3.3 First contact failed

| Area | Problem | Now |
|---|---|---|
| Install | The quickstart failed on a clean install: the spaCy model was never mentioned | Documented |
| CLI | `--pipeline raw` and `structured_only` ended in `PIPELINE_NOT_FOUND` | Both work |
| CLI | Logs were written to stdout, so `--format json` was not valid JSON | Logs go to stderr and are silent by default |
| Report | The same event was listed as observed and as rejected ("Actor is not a proper noun: 'Smith'") | Listed once |
| Web | CSS and JavaScript returned 404 | Served |
| Web | Saving history accepted a crafted ID and wrote **outside its folder** | IDs are validated |
| Web | Any website could call the local API (open CORS), with debug mode on | CORS removed, debug off, bound to `127.0.0.1` |

## 4. Why a green test suite did not show it

- **CI skipped the language tests.** Without the spaCy model, 187 tests were skipped and 417 passed, and that was reported as success. CI now installs the model and treats a missing one as an error.
- **The tests did not cover it.** With the model installed, the original code passed 594 tests. After the first round of fixes it passed the same 594. The suite could not tell the difference.
- **One validation could not fail.** `tests/validation/test_neutralization.py` ended in `pass`. It now makes real assertions.

`tests/test_fact_integrity.py`, `tests/test_cli.py` and `tests/test_web.py` cover the failures above.

## 5. How it works now

### 5.1 Factuality

Every event now records whether the narrator **asserts** it (`ntnrt/nlp/factuality.py`):

| Value | Example, for the verb "hit" |
|---|---|
| `asserted` | I hit him. |
| `denied` | I did not hit him. |
| `reported` | He said I hit him. |
| `hypothetical` | If I had hit him… · He may have hit me. |
| `unrealized` | He tried to hit me. |
| `uncertain` | Maybe I hit him. |
| `question` | Did I hit him? |
| `quoted` | "You hit him!" he yelled. |

Only `asserted` events can be listed as observed. The structured JSON output carries the value for each event. The idea of labelling events this way comes from published work on event factuality and veridicality (for example [veridicality research](https://www.asc.ohio-state.edu/demarneffe.1/papers/coli_veridicality.pdf)).

The rule runs in both directions: "I hit Officer Smith" is still reported as an observed event. NTNRT must not favour the narrator either.

### 5.2 Names

A pronoun is replaced with a name only if exactly **one** person fits (`ntnrt/nlp/referents.py`). With two officers present, "He grabbed my arm" stays unresolved. A job title says nothing about gender.

**The cost is real:** more quotes and events are now listed as unresolved. That is deliberate. A visible gap can be corrected by a reader; a wrong name cannot be noticed.

### 5.3 Denials

What the narrator says did **not** happen has its own section, directly after the observed events:

```text
DENIALS (as stated by Reporter)
  ABOUT REPORTER:
    • I did not hit Officer Smith.
  ABOUT OTHERS:
    • Officer Smith never told me why I was stopped.
```

- **Whole sentences only.** "I did not hit him until he hit me" is never shortened to "I did not hit him".
- **Only the narrator's denials.** "He said he did not hit me" and "Officer Smith said I did not cooperate" are not listed.
- **Not verified.** The section says so.
- In the JSON, each atomic statement has a `denial` field: `reporter`, `other` or `null`.

### 5.4 Removing words without breaking the sentence

Many rules delete or reframe one loaded word. They could not see the sentence around it, so they broke it or, worse, changed a denial. `ntnrt/nlp/modifiers.py` now checks the parse first:

| Narrative | Before | Now |
|---|---|---|
| "I did not intentionally push him." | *I did not push him.* | Unchanged |
| "I was not completely unconscious." | *I was not unconscious.* | Unchanged |
| "They were not brutal." | *They were not.* | Unchanged |
| "They were brutal." | *They were.* | *They were described as brutal.* |
| "The aggressive officer shouted." | *The described as aggressive officer shouted.* | *The officer described as aggressive shouted.* |
| "He acted viciously." | *He acted.* | *He acted in a manner described as vicious.* |
| "The maniacs attacked me." | *The s made physical contact with me.* | *The individuals made physical contact with me.* |
| 'He yelled "You are a psychotic maniac!"' | *He yelled "You are a!"* | Unchanged: it is a quote |

- **Negation:** a word inside a denial is never removed.
- **The narrator's own admissions** ("I was aggressive") are left alone, not turned into someone else's description.

### 5.5 Milder words, with the original beside them

Some rules describe a physical act in milder words. The project owner's decision (2026-12-23): "we keep the rules but we keep the original words too, we do it structured". The narrative uses the milder word, and the report pairs it with the narrator's own:

```text
ORIGINAL WORDING (Reporter's own words)
  • "attacked" → "made physical contact with"
      Reporter's sentence: Officer Smith attacked me.
```

- A rule opts in with `keep_original: true`. Today: "attacked" / "assaulted", "assaulting", and the accusations in 5.7.
- "Slammed" and "threw" are not softened. The project owner's decisions (2026-12-24): "Keep threw", "yes fix the slammed". They name acts somebody can see; "pushed" and "moved" hid the force.
- This section and the denials are shielded from the passes that rewrite the finished report (`ntnrt/render/verbatim.py`).
- In the JSON, `original_wording` lists the word, its replacement, the whole sentence and the rule.
- Rules that only *label* text used to block rules that change it, so some replacements never ran. That is fixed.
- Observed events are built from the original text, so they still say "attacked".

### 5.6 Quotes are never edited

What someone is quoted as saying is evidence, so no step may change it. One definition of a quote (`ntnrt/nlp/quotes.py`) is used by segmentation, the policy rules, and every pass that tidies text.

| Narrative | Before | Now |
|---|---|---|
| 'He yelled "The cop wanted to kill me."' | *He yelled "The cop -- reporter infers intent to cause harm --"* | Unchanged |
| 'He yelled "Call the cops!"' | *He yelled "Call the officers!"* | Unchanged |
| 'He yelled “I was innocent. They slammed me.”' (curly quotes) | *They pushed me* (a rule since removed, 5.5) | Unchanged |
| "I didn't see the brutal cop who wasn't there." | *the cop*: the text between two apostrophes counted as a quote | *the officer* |

- Curly quotes and apostrophes, which phones type by default, become straight ones on input. The words do not change.
- If a quotation mark is missing, NTNRT protects only the quotes it can pair with confidence.
- Quoted text is not neutralized, so loaded words inside a quote appear in the report.

### 5.7 Accusations

An accusation joins an act to a judgment. NTNRT keeps the act and marks the judgment as the narrator's (`_categories/accusations.yaml`, `ntnrt/nlp/claims.py`):

| Kind | Narrative | Report |
|---|---|---|
| Judgment on an act | "I was **illegally** searched." | *I was searched.* · listed: "illegally" → (left out) |
| A neutral word exists | "They **murdered** my brother." | *They killed my brother.* · listed: "murdered" → "killed" |
| No neutral word | "The officer **lied** to me." | *The officer allegedly lied to me.* |
| A label on a person | "He is a **liar**." | *He is described as a liar.* |

- **A grave act never gets a weaker word.** "He sexually assaulted her" used to become *He sexually made physical contact with her*. It is now *He allegedly sexually assaulted her*.
- **Only the narrator's assertions about someone else change.** Denials, the narrator's own admissions, questions, conditions and other people's words stay as written. This also applies to "attacked": "I never attacked him" used to become *I never made physical contact with him*, a different denial.
- **"I was raped" stays as written.** It accuses nobody, and "allegedly" would only cast doubt on the narrator.
- **Nouns count too.** "It was a cover-up" becomes *It was described as a cover-up*, and "The harassment got worse" becomes *The alleged harassment got worse*. It used to become *It was a disputed process*, which hid the claim. "The murder trial", "accused of theft" and "I reported the theft" stay: a charge or a report is already attributed.
- **The narrator's own conclusions are claims.** "I found out he lied" and "which proves they lied" are marked. "She said he lied" is not: that is her claim.
- **The final scrub reads the sentence as well.** It used to turn "It was not harassment" into *It was not -- reporter characterizes conduct as harassment --*.
- **An accusation is never an observed event.** That includes "started harassing me". A judgment inside an event is marked: "received an **allegedly** harassing letter".

- **Two sources of words.** The hand-written rules come first, because they know a neutral word for the act. Behind them stands a list of about 1,160 words (`ntnrt/nlp/data/accusations.txt`), taken from the dictionary WordNet: narrower words of "deceive", "crime", "wrongdoer", "dishonest" and similar, words defined with them, and words derived from them. Words that are often harmless ("force", "runner", "arrest") were taken out by hand. Whether a listed word accuses anyone is still decided by the sentence.
- **A denial of a label stays.** "I am not a bully" used to become *I am not an individual*, and "Did he bully her?" *Did he individual her?*

**Measured, and the earlier figure corrected.** This document used to say that 28 of 30 accusations were attributed. The author of the rules had written those 30. Measured on words from an outside source, it was **about 1 in 4**.

The new test takes its accusing words from [FrameNet](https://framenet.icsi.berkeley.edu/) 1.7 (Berkeley, CC BY 3.0) and puts them in plain sentences ("The clerk ... my papers last week."). The words were split at random. One half was used while working. The other half was scored once, after the code was committed:

| Locked half | Before | Now |
|---|---|---|
| Accusations marked as the narrator's claim | 52 of 225 (23%) | **174 of 225 (77%)** |
| Marked, or listed under PLEASE CHECK | 52 of 225 (23%) | 192 of 225 (85%) |
| Denials, admissions, questions and other people's words left as written | 187 of 191 | 188 of 191 |
| Everyday sentences (from FrameNet) that were reworded | 4 of 250 | 6 of 250 |

| By kind | Before | Now |
|---|---|---|
| Verbs ("He ... me") | 21 of 54 | 47 of 54 |
| Labels on a person | 8 of 36 | 34 of 36 |
| Acts ("It was ...") | 10 of 48 | 40 of 48 |
| Phrases | 4 of 18 | 12 of 18 |
| Qualities ("The manager was ...") | 9 of 69 | 41 of 69 |

- The working half went from 50 to 186 of 227 (82%).
- After scoring, the 3 changed harmless sentences ("I am not a bully") were fixed, so the locked half now keeps 191 of 191. The 77% did not move.
- **Limits of this test.** The sentences are short and built from templates. The author saw FrameNet's word lists while building the test, and saw which working-half words failed before choosing the dictionary's word families. Real narratives are harder (5.12).

**PLEASE CHECK.** Some judgments hang on a weaker word, or on no single word at all. NTNRT leaves those as written and lists them above the narrative, with the narrator's whole sentence (`ntnrt/nlp/doubtful.py`; in the JSON, `wording_to_check`). A table of word weights adds more, and says which words counted (`ntnrt/nlp/accusation_table.py`):

| Narrative | Listed as |
|---|---|
| "The clerk **concealed** my papers." | accusation or judgment |
| "He drove a **stolen** car." | accusation or judgment |
| "She did it **to punish me**." | motive or state of mind |
| "He **knew** I was innocent." | motive or state of mind |
| "They were **in on it** together." | secret agreement |

**The last look.** Every strong word that is still neither marked nor listed is listed too: "I filed evidence of **fraud** with the police", "not entitled to act as an **unlawful** collector". Not listed: the fraud department, an identity theft report, denials, the narrator's own admissions, questions, rules and other people's words. "I feel this is **unfair**" is listed as *Reporter's opinion*. A misspelled word ("dishonnest") is listed if it is no English word. On passages read before, 16 of 198 accusations are now neither marked nor listed; it was 37. On new text it is not measured yet ([step 2](milestones/quality_milestone.md#step-2-no-silence-result)).

A further 390 weaker words feed this list. It is a help, not a guarantee: of the 225 locked accusations, 33 were neither marked nor listed. In everyday text it also names some harmless words (12 of 250 sentences).

"He threatened me" and "He strangled her" stay as written on purpose: they describe what was done.

### 5.8 Passive voice

"I was falsely arrested" was listed as the observed event *Reporter arrested.*, and "Officer Smith was hit by Marcus Johnson" as *Officer Smith hit.* The person something is done to is no longer taken for the person who did it: *Reporter was arrested.* · *Marcus Johnson hit Smith.*

### 5.9 Whole stories with known facts

[`data/narratives/narratives.yaml`](../data/narratives/narratives.yaml) holds 26 invented stories: a workplace dispute, a traffic stop, neighbours, a hospital, a non-native speaker, a landlord, a school, online harassment, a car accident, a protest and others. For each one the file lists the facts: who did what, what the narrator denies, who is who, and which dates are named. `tests/test_narratives.py` compares the report with that list.

The facts are written from the story, not copied from NTNRT's output. Twelve stories came first. Four more were written after the fixes for those twelve, to test the fixes on unseen text, and they found further faults. Seven more came with the observed events (5.10).

| Part of the report | Before | Now |
|---|---|---|
| Who did it | "A white van driven by Oscar Lund came out…" → *Oscar Lund came out of a side street.* | *A white van came out of a side street.* |
| What was done | "I stopped paying rent in March" → *Reporter stopped.* | *Reporter stopped paying rent in March.* |
| Misread grammar | "I am cleaning lady in hotel" → *Reporter cleaned lady.* | Not an event |
| Parties | Everyone without a title was "(Witness)", also the accused supervisor | *Karen Doyle (Reporter's supervisor)*, or only the name if the story does not say |
| Officers | "(Subject Officer)", also for one who helped | "(Officer)" |
| Dates | "I have worked there for six years" → *Date: six years* | Durations are not dates; every date named is listed |
| Context line | *An encounter occurred […] Reporter reports feeling frightened* for "I was shocked" | Removed. It joined the first date, the first time and every officer into one event |
| Timeline days | One "three months later" was counted again for later events: day 91, 181, 271 | Counted once. A time belongs only to the sentence that states it |
| Timeline order | "released at 2 AM" listed before the arrest | The order in which the Reporter tells it |
| Descriptions | An insult *quoted from* the harasser was listed as the Reporter's own description | Left out |
| Narrative | "I am not saying he meant to hurt her" → *…he appeared to mean to hurt her* | Unchanged |
| Narrative | "I braked but I could not stop" → *I braked. But I could not stop* | One sentence |

The truth list had mistakes too. It left out true events such as "Reporter drove a blue Honda"; those were added after checking them against the story.

### 5.10 Observed events, one clause at a time

Until now two separate extractors produced the observed events, and their results were merged and filtered. They missed about half of what a camera would have shown, and they still stated things that did not happen:

| Narrative | Before | Now |
|---|---|---|
| "Officer Smith **almost** hit me with his car." | *Officer Smith hit Reporter with his car.* | Not an event |
| "I **nearly** fell down the stairs." | *Reporter fell down the stairs.* | Not an event |
| "I **barely** touched Officer Adler." | *Reporter touched Ruth Adler.* | Not an event |
| "I **was leaving** the house when…" | *Reporter left the house.* | *Reporter was leaving the house.* |
| "She handed me a ticket." | Missing | *Dana Reyes handed Reporter a ticket.* |
| "I saw a man in a red jacket punch a cyclist." | Missing | *A man in a red jacket punched a cyclist.* |

[`ntnrt/nlp/observed_events.py`](../ntnrt/nlp/observed_events.py) replaces both. It builds each line from one clause: the actor, the verb in the tense it was told in, whom or what it was done to, and where. Events are listed in the order the Reporter tells them. Unnamed people can act ("A security guard followed Reporter to the exit").

**Who "he" is.** [`ntnrt/nlp/referents.py`](../ntnrt/nlp/referents.py) names someone only if one person in the story so far fits. This follows the most cautious rule of [CogNIAC (Baldwin, 1997)](https://aclanthology.org/W97-1306.pdf), which leaves unclear pronouns alone. The answer is found once per report ([`ntnrt/nlp/people.py`](../ntnrt/nlp/people.py)), and the list of people, the events, the quotes and the data all use it: one label per person, and "the partner (not named)" for somebody without a name ([details milestone, step 3](milestones/details_milestone.md#step-3-actors-2026-12-25)). A looser rule, the last sentence that mentions anyone, turned "I found my father on the floor. Dawn Pratt was in the hallway. I lifted him into the bed" into *Reporter lifted Dawn Pratt into the bed*. A test now covers this.

**How much it finds.** Every story lists all acts a camera would show (`events`). What NTNRT does not find is listed under `missing`; the test fails if that list is wrong in either direction.

| Stories | Before | Now | False lines now |
|---|---|---|---|
| All 23 | 73 of 189 | 151 of 189 | 0 |
| Of these, the last three, written after the code | 9 of 38 | 25 of 38 | 0 |

Since 5.14 the first row stands at 152 of 190, and many of the other 38 acts are listed under EVENTS WITH AN UNCLEAR PERSON.

The last row is the fairest estimate for new text by the same author. Real narratives do worse (5.14, 5.15). One rule was tightened because of those three stories; nothing was added to find more in them.

### 5.11 The clean report

A choice made with the input (`details`, or `clean_report` for names and numbers only), as [`SCOPE_AND_ETHICS.md`](SCOPE_AND_ETHICS.md) §6 describes. Code: [`ntnrt/nlp/clean_report.py`](../ntnrt/nlp/clean_report.py).

1. **Identifiers go before the first pass.** They cannot reach the report, the JSON, the trace, the logs or the saved history.
2. **The analysis works on stand-in names**, because it must see that "Officer 1" is a person. A label such as "Officer A" lost observed events; with stand-ins, all 23 stories keep every one.
3. **Stand-ins become labels everywhere in the result**, and positions in the text are recalculated.
4. **If any step fails, nothing is returned.** There is no fallback to a report with names.

Two people never share a label on purpose: with two Marshes in the story, a bare "Marsh" becomes "Person 1 or Person 2".

**What was taken out can be kept apart** (`Options(details="separate")`): who stands behind each label, and where in the text. Before it is returned, code puts it back into the labelled narrative; if that does not give the original exactly, there is no result. How it was tested: [the results of the details milestone](milestones/details_milestone.md#14-results).

**Seven kinds, each with its own choice:** people, numbers, organizations, places, dates, vehicles, descriptions. The last five are found by [`ntnrt/nlp/things.py`](../ntnrt/nlp/things.py):

- **Organizations say what they are** by their last word (hospital, school, LLC), or are on a short list of well-known companies.
- **Places** come from the list of places, and from words such as Street and Park. A name that is also a surname counts as a place only where it stands like one ("in Dayton").
- **Dates move together,** all by the same number of days, so that order and distance stay right for the timeline. Times keep their order and their half of the day. The reader sees labels, not the moved dates.
- **Not found:** a company without such a word that is not on the list, unless the narrator works there; a job that points to one person; "noon", "yesterday" and other words without a date.

#### Which capitalized word is a person?

Code: [`ntnrt/nlp/proper_names.py`](../ntnrt/nlp/proper_names.py). The language model alone misses many names it has not seen, so the question is turned around: **a capitalized word is a person unless something shows that it is a place, a company or an ordinary word.** The evidence is:

| Evidence | Example |
|---|---|
| What the word does in the sentence | "**Rose** handed me a rose", but "**Mark** my words" |
| What stands before or after it | "moved to **Austin**", but "gave it to **Austin**" |
| Lists: first names, surnames, places, companies and nationalities | [`ntnrt/nlp/data/`](../ntnrt/nlp/data/); each file names its source |
| How the text is written | in ALL CAPITALS, a capital proves nothing |

A word that is also the surname of somebody in the story counts as that person wherever it acts like one: after "Officer Marsh", "Marsh is rude" is about the officer and "Marsh gas" is not.

A word that stays although it could be a name is **listed at the top of the report**: "These words were kept, but could be names: Jordan, Skip." The reader checks a few words instead of everything.

#### Measured

The names come from the [Faker](https://github.com/joke2k/faker) project, not from the author of the rules; the sentences are the author's. Half was used while writing the rules. The other half was scored once, before any fix based on it:

| Second half, 30 sentence patterns | Before | After |
|---|---|---|
| Unfamiliar names, 25 countries | 71% of 340 | **99%** |
| Names that are also words or places ("Skip", "Brooklyn") | 64% of 128 | **90%** |
| Sentences without a person where a word was wrongly replaced | 12 of 95 | **0 of 95** |

The first version of this document reported 28 of 31 names (90%), from sentences by the author alone. **That number was too good.** Checking further found that names with letters beyond basic accents ("Žaneta", "Łukasz") were almost never replaced: 7 of 350. After the fix it is 350 of 350, measured on the same names that showed the error.

These are single sentences. The real narratives in 5.12 have their names removed already, so they cannot test this.

#### Known misses

- Some names that are also ordinary words: "Skip told me to sit down". Most are listed, not all.
- Names without capitals, unless they are common in the United States: "i saw thandiwe".
- Names in scripts without capitals (Arabic, Chinese) are listed, not replaced.
- Nicknames without a hint: "Big Red pushed me" ("a man they call Big Red" works). Jobs that point to one person: "the only dentist in town".
- A person can be recognisable from the events, and from every kind that was not chosen.

### 5.12 Real narratives

Until 2026-12-24, NTNRT had only been tested on text written by the author of the fixes. This section measures it on what real people wrote.

**Where the text comes from.** Two published sources, both with personal details already removed by the publisher:

| Source | What it is | Used |
|---|---|---|
| [CFPB narratives archive](https://www.consumerfinance.gov/foia-requests/foia-electronic-reading-room/cfpb-consumer-complaint-database-narratives-archive/) | Complaints about banks and debt collectors, published with the writer's consent; the [CFPB treats them as public domain](https://www.consumerfinance.gov/about-us/newsroom/the-cfpb-to-cease-discretionary-publication-of-complaint-narratives-and-visualizations/). Only 2011 to 2018, before AI-written complaints. | 222 |
| [NASA ASRS report sets](https://asrs.arc.nasa.gov/search/reportsets.html) | Aviation incidents, told by crew and mechanics | 85 |

**Method.** 307 narratives in three samples. The first (103) was read while fixing. The second (104) and the third (100) were locked and scored **once**, after the code was committed. The old and new reports were mixed and judged without a label saying which was which.

- **Wrong:** says something the source does not say, such as a denial reversed, somebody else's act or a changed amount.
- **Garbled:** true, but broken or cut so that it says little.

**Result on the third sample, which played no part in any fix:**

| | Before | Now |
|---|---|---|
| Observed events that are **wrong** | 12 of 202 (5.9%) | **8 of 188 (4.3%)** |
| Observed events that are garbled | 32 of 202 (15.8%) | **19 of 188 (10.1%)** |
| Changed sentences that are wrong | 1 of 55 | 1 of 46 |
| Changed sentences that are garbled | 18 of 55 | **10 of 46** |
| Crashes, empty reports | 0 | 0 |

**The second sample showed that the first fixes were too narrow.** Wrong events only fell from 20 of 267 (7.5%) to 17 of 253 (6.7%), and two of the 17 reversed a denial. Its faults were then fixed, which is why a third sample was needed. Fixing the faults of a sample and then quoting that sample would have shown a much better number, and a false one.

**Accusations were the weakest part.** The third sample contains 65 passages in which the narrator accuses somebody. That round did not improve them. Section 5.13 has the work that followed.

| Accusing passages | |
|---|---|
| Marked as the narrator's claim | **29 of 65 (45%)** |
| Only listed under PLEASE CHECK | 3 of 65 |
| Neither: stated as fact | **33 of 65 (51%)** |

The FrameNet test in 5.7 gave 77%, on short sentences. Real writers use nouns and set phrases ("in violation of", "forging documents", "a victim of fraud"), misspell ("harrasing me") and accuse twice in one sentence. All 65 are in the review file.

**What was fixed.** The sentences below are modelled on the faults:

| Narrative | Before | Now |
|---|---|---|
| "**At no time** was I ever told about the fee." | *Reporter was told about the fee.* | Not an event |
| "**Nor** was I given a phone call." | *Reporter was given a phone call.* | Not an event |
| "I drove to a branch which was far away and completed the form." | *A branch completed the form.* | Not an event |
| "I have paid **almost** $19." | *Reporter paid $19.* | *Reporter paid almost $19.* |
| "My card was used **fraudulently**." | *My card was used.* | *My card was used in a manner alleged to be fraudulent.* |
| "I got a letter stating I am **delinquent**." | *...stating I am individual.* | Unchanged |
| "They **threatened** me." | *They made statements described as threatened me.* | Unchanged |
| "It **is illegal** for a collector to call at work." | *It is described as illegal...* | Unchanged: it states the law |
| "Please help ... this is not mine!!!" | *Please help. This is not mine!* | Unchanged |

- Words a court could settle now read "an **allegedly** fraudulent loan". Opinions keep "a man **described as** cruel".
- "Tried to" is hedged only before a harmful act ("tried to hit me"), not before "tried to call".
- A sentence that no rule changes keeps its own punctuation. A capital at its start and a missing final period are still added.

**Limits.**

- One person, the author of the fixes, judged everything. Every wrong or garbled line of the third sample is in [REAL_NARRATIVES_REVIEW.md](REAL_NARRATIVES_REVIEW.md), so that others can disagree.
- With 188 events, 4.3% is a rough figure. The difference from 5.9% is small enough to be partly chance.
- Bank complaints and aviation reports are not police or workplace complaints. All are in US English.
- Missing events were not counted here (see 5.14). 20 of the 100 reports have no observed event at all, and some of those stories do contain one ("i deposited a check").

### 5.13 The accusations that real writers make

Section 5.12 found that half of the accusations in real complaints were stated as fact. This round is about those.

**Method.** The sentences found in 5.12 were working material. Then 120 new complaints were drawn at random and locked. The code was committed, the sample was read, and its 98 accusing passages were written down before NTNRT ran on it. Old and new code were scored once.

**Result on the new sample, which played no part in the fixes:**

| 98 accusing passages | Before | Now |
|---|---|---|
| Marked as the narrator's claim | 42 (43%) | **53 (54%)** |
| Not marked, but listed under PLEASE CHECK | 6 (6%) | **18 (18%)** |
| **Neither: stated as fact, without a warning** | 50 (51%) | **27 (28%)** |

On the working material the last row fell from 52% to 16%. The new sample shows the honest figure: the fixes help, but part of them only fits the sentences they were made for.

**After that,** the general faults seen in the new sample were fixed too. The same 98 passages now give 54 marked, 27 listed and **17 (17%) stated as fact**. That figure is *not* independent. On new complaints, expect a figure closer to 28%.

**What was fixed.** The sentences below are modelled on the faults:

| Narrative | Now |
|---|---|
| "The lender is **in violation of** state law." | *The lender is in **alleged** violation of state law.* |
| "They are **breaking the law** by calling me at work." | *They are **allegedly** breaking the law by calling me at work.* |
| "They told me I had been late **which is a complete lie**." | *...which is **described as** a complete lie.* |
| "I asked them to **stop harassing** us." | *I asked them to stop **allegedly** harassing us.* |
| "They keep **harrasing** me." | *They keep **allegedly** harrasing me.* |
| "They sent **false information** to my employer." | *They sent **allegedly** false information to my employer.* |
| "I was **scammed**." | Unchanged, and listed under PLEASE CHECK |
| "They closed my account **without my consent**." | Unchanged, and listed under PLEASE CHECK |

**No new false alarms were found in the wording.** Denials, questions, "a false alarm", "any fraudulent charges" and other people's accusations stay as written, and each has a test. No sentence changed by this work in the 120 complaints says something the source does not say.

**A hidden fault in the rule engine.** It skips a rule pattern that does not compile, without a word. A misplaced bracket switched off "committed fraud" during this work, and only a look at the output showed it. A test now compiles every pattern. It found two older rules in the optional `law_enforcement` profile that have never worked (`cf_conjunction_start`, `cf_verb_start`). They are named in the test. **Repaired 2026-12-24:** the break was an inline `(?i)` flag after `^`, which Python refuses; the engine already compiles case-insensitively, so the flag was removed. The six golden reports were compared before and after the repair and are identical — the events these rules disqualify were already quarantined by the actor check (`no_valid_actor`), so nothing a reader sees changes.

**Limits.**

- One person chose the passages, wrote the fixes and did the scoring. All 98 passages are in [REAL_NARRATIVES_REVIEW.md](REAL_NARRATIVES_REVIEW.md).
- All 120 texts are complaints about banks and debt collectors.
- PLEASE CHECK got longer: from 22 to 40 entries over the 120 complaints. About 8 of the 40 accuse nobody ("Discover **thinks** that I am abroad").
- Some wording is stiff: *stop allegedly harassing me*.
- An older fault remains: "Due to my concern that this **was a scam**" becomes *...that this was **described as** a scam*, although nobody described it so.

### 5.14 The events that real writers tell

Section 5.12 did not count missing events. This round is about them, and about not adding false ones on the way.

**Why they were missing.** In 120 complaints read for this, NTNRT looked at 1,193 past clauses and dropped most of them for a good reason (speech, thoughts, hearsay, denials). These reasons were not good:

| Reason | Example that was dropped |
|---|---|
| Only people could act | "The bank closed my account." |
| "They", "we" or "it" was not resolved | "They changed the locks." |
| The object stands before the verb | "The letter I received was wrong." |
| Any "tried to" was taken for a thought | "I tried to log in to my account." |
| Run-on sentences were read as speech | "I went to the branch, it was closed." |

**A section for unclear people.** Guessing who "they" are would put an act on the wrong person. Leaving the line out hides the act. So the report has a new section, **EVENTS WITH AN UNCLEAR PERSON**, in which the narrator's own word stands in quotation marks: *"They" changed the locks.* Police writing guides ask for the same care: [every pronoun must point to one identifiable person](https://www.dcjs.virginia.gov/sites/dcjs.virginia.gov/files/training-events/5330/writing_primer_2019.pdf). OBSERVED EVENTS itself still contains no unresolved person.

**One statement per event.** The report used to list an event and then repeat the same clause under two other headings (since replaced by SENTENCES WITHOUT A LISTED EVENT) as one that "couldn't be normalized". An excerpt is now left out if everything it says took place is already listed. The "Event Validation: 1/4 passed" line is gone; it counted an older check, not the list above it.

**Method.** The code was committed. Then 60 new narratives were drawn at random (45 bank complaints, 15 aviation reports) and read, and 245 acts were written down before NTNRT ran on them. Old and new code were scored on that list.

**Result on the new sample, which played no part in the fixes:**

| 245 acts | Before | Now |
|---|---|---|
| Under OBSERVED EVENTS | 91 (37%) | **104 (42%)** |
| Under EVENTS WITH AN UNCLEAR PERSON | no such section | **40 (16%)** |
| **Missing from both** | 154 (63%) | **101 (41%)** |

| Lines in the report | Before | Now: observed | Now: unclear person |
|---|---|---|---|
| All | 123 | 142 | 50 |
| **Wrong** | 6 (4.9%) | **8 (5.6%)** | 2 (4%) |
| Garbled | 9 (7.3%) | 8 (5.6%) | 2 (4%) |

Of the 56 narratives that tell an act, 11 had no observed event before and 6 have none now.

**What this means.** Most of the gain comes from the new section. OBSERVED EVENTS itself improved only a little, and its share of wrong lines did not improve. Two of the 8 wrong lines are new, and both break a rule of this project: they listed an accusation as an event (*Reporter's account was hacked.*).

**After that,** those faults were fixed too, with some simple misses ("I went online", "Ive disputed two accounts"). The same sample now gives 114 observed, 41 unclear and 90 missing. All 8 wrong observed lines are gone; one wrong line is left in the other section. These figures are *not* independent. On new text, expect the table above.

| Narrative | Before | Now |
|---|---|---|
| "I have not given my permission, **nor have I applied** for any loans." | *Reporter applied.* | Not an event |
| "While I was flying the aircraft it lost power and **was damaged**." | *Reporter was damaged.* | Not an event |
| "He caught me **off guard** and I gave him my card number." | *Reporter gave the guard Reporter's card number.* | *Reporter gave "him" Reporter's card number.* |
| "I turned in both keys." | *Reporter turned in.* | *Reporter turned in both keys.* |

**Limits.**

- One person wrote the list of acts, the fixes and the scores. All 245 acts and every wrong or garbled line are in [REAL_NARRATIVES_REVIEW.md](REAL_NARRATIVES_REVIEW.md#events-in-the-fifth-sample).
- The first count was too kind and was corrected; the review file says how.
- 8 wrong lines of 142 is a rough figure. It is too small to tell 5.6% from 4.9%.
- Accusations did not get worse: 5.13's passages give the same result as before.

### 5.15 The events that were still missing

Section 5.14 ended with 4 acts in 10 missing. This round looked for them.

**What changed.**

| Reason | Example that was dropped | Now |
|---|---|---|
| The sentence has no subject | "Received a statement from the bank." | *(No person named) received a statement from the bank.* |
| The act stands after another clause | "I realized it was a scam and went to my bank." | *Reporter went to Reporter's bank.* |
| Something was done to a thing | "The mileage was checked." | *The mileage was checked.* |
| Something happens to a thing | "The rescue squad arrived at the jet." | *The rescue squad arrived at the jet.* |
| Shares and amounts | "I consolidated all of my debt." | *Reporter consolidated all of Reporter's debt.* |

**Nobody is guessed.** English drops the subject in diaries and other short registers, which linguists call ["diary drop"](https://eprints.kingston.ac.uk/25728/1/Scott-K-25728.pdf). It is usually "I", but no source was found that says it always is. Police writing guides ask the writer to [say who acted](https://www.dcjs.virginia.gov/sites/dcjs.virginia.gov/files/training-events/5330/writing_primer_2019.pdf). So NTNRT writes **(No person named)** and puts the line under EVENTS WITH AN UNCLEAR PERSON. If a name stands right before the verb and the parse does not connect them, the line is left out.

**Method.** The same as in 5.14, twice. Each time the code was committed, then new narratives were drawn, read, and their acts written down before NTNRT ran on them. The second time also covers what was learned from the first.

**Result on new text, which played no part in the fixes:**

| | Sixth sample (60 narratives, 278 acts) | | Seventh sample (40 narratives, 200 acts) | |
|---|---|---|---|---|
| | Before | Now | Before | Now |
| Under OBSERVED EVENTS | 125 (45%) | **134 (48%)** | 71 (36%) | **78 (39%)** |
| Under EVENTS WITH AN UNCLEAR PERSON | 49 (18%) | 50 (18%) | 49 (25%) | 52 (26%) |
| **Missing from both** | 104 (37%) | **94 (34%)** | 80 (40%) | **70 (35%)** |
| Lines in both lists | 220 | 237 | 155 | 168 |
| **Wrong lines** | 2 (0.9%) | 3 (1.3%) | 5 (3.2%) | 6 (3.6%) |
| Garbled lines | 24 (11%) | 27 (11%) | 12 (8%) | 15 (9%) |

**What this means.** The gain is small: about 4 acts in 100 in the first sample and 5 in 100 in the second. About one act in three is still missing. The rules work on the sentences they were written for, but every new narrative brings other ones. More rules of this kind will bring less and less.

One wrong line in each sample is new. In the seventh it came from this round's own feature: the text names Commerce Bank, and the report said *(No person named) sent Reporter a letter.*

**After that,** the faults of the seventh sample were fixed too: all 6 wrong lines are gone, at the price of a few right ones. The sixth sample now gives 153 observed, 53 unclear and 72 missing. These figures are *not* independent. On new text, expect the table above.

**Limits.**

- One person wrote the lists of acts, the fixes and the scores. Every act and every wrong or garbled line is in [REAL_NARRATIVES_REVIEW.md](REAL_NARRATIVES_REVIEW.md#events-in-the-sixth-sample), with the corrections made after the first counts.
- The numbers of wrong lines are too small to say whether that share rose.
- Running NTNRT on 547 narratives already read found a crash that the tests had not: a bracket taken for the subject. It is fixed and has a test.
- Accusations did not get worse: the passages of 5.7 and 5.13 give the same result as before.

### 5.16 Less work for the same report

**Decided (2026-12-24):** NTNRT stays on the small language model. The project owner's words: "the goal is not to consume the earth, on the contrary, OPTIMIZE".

**The larger models that were tried.** 50 new narratives were drawn and 218 acts written down before any model ran on them.

| | Small (in use) | Large | Transformer |
|---|---|---|---|
| Download | 12 MB | 382 MB | 436 MB, plus PyTorch |
| Acts missing | 75 | 68 | 61 |
| Accusations missed, of 35 | 10 | 8 | 8 |
| Seconds per report, one core | 0.3 to 0.8 | 0.2 to 0.9 | 4 to 21 |
| Memory | 0.7 GB | 1.3 GB | 3 GB |

The transformer finds more, at more than ten times the work. The counts are the automatic ones. They were not corrected by reading, as those in 5.15 were, because the test was stopped. The times were taken before the savings below.

**What was wasted.** Two things were done again and again:

- **Parsing.** About 7 parses in 10 repeated a text already parsed for the same report. [`spacy_loader.py`](../ntnrt/nlp/spacy_loader.py) now keeps each parse until the report is done, then drops it, so no narrative stays in memory.
- **Search patterns.** Python remembers 512 of them and NTNRT has more, so it kept rebuilding the same ones. [`patterns.py`](../ntnrt/core/patterns.py) builds each one once.

| | Before | Now |
|---|---|---|
| Processor time for 40 real reports | 22.0 s | **7.5 s** |

All 40 reports came out exactly the same.

### 5.17 The new name, and code nobody used

NNRT became **NTNRT** on 2026-12-24. The report text did not change. Quotes from before that date keep the old name.

About 4,400 lines were removed: a backup copy of the report renderer, an unused extractor built on a 3.8-billion-parameter model, four validators and 60 functions and classes that nothing called, and two old test scripts that gave wrong answers. 40 real reports came out exactly the same before and after.

### 5.18 Witnesses

Someone is listed as "witness, according to Reporter" if the narrator calls them a witness, or says that they saw, heard or filmed what happened. Code: [`ntnrt/nlp/witnesses.py`](../ntnrt/nlp/witnesses.py).

| The narrator says | In the report |
|---|---|
| "My neighbor, Marcus Johnson, … witnessed the entire horrifying assault" | *Marcus Johnson (Reporter's neighbor; witness, according to Reporter)* |
| "A rude customer filmed him" | *a customer (witness, according to Reporter)* |
| "Paul Whitaker says he saw the car hit me" | *Paul Whitaker (witness, according to Reporter)* |
| "Dana Price saw the letter", "Dr. Stone saw the bruises", "Rosa saw the accident on the news" | not a witness |
| "Marcus did not see anything", "maybe Omar saw the crash" | not a witness |

**Measured.** 60 sentences were written with their answers before the code. 22 were used while writing it. On the other 38, the first run had 37 right. After the fixes, 24 new sentences were written, and 23 were right. All 84 are tests now, and all pass. The sentences and the code have the same author, so expect more misses in real text.

In 683 real and invented narratives, one person was wrongly marked and one wrongly described ("the passengers" for one of them). Both are fixed; the others were read and are right. Real witnesses are rare there: the complaints are about banks and flights.

### 5.19 Police stories

**Source.** First-person accounts in the [records of police complaints in Mount Vernon, New York](https://huggingface.co/datasets/MatthewAIExplorer/mount-vernon-police-complaints): complaints, sworn statements and officers' own reports. They name real people in painful situations and the page states no licence. So they were read on one machine only. No name and no sentence from them is in this repository; the tests use invented sentences.

**Method.** The texts were cut from their forms and scanning errors were corrected. The acts, accusations and witnesses were written down and locked before NTNRT read each sample. The counts below were corrected by reading every line, because automatic matching errs both ways.

| | First sample | Fresh sample |
|---|---|---|
| Texts | 19 (14 by civilians, 5 by officers) | 9 (3 by civilians, 6 by officers) |
| Acts written down | 206 | 75 |
| Listed with the right person, first run | 109 | 46 |
| Listed, person unclear | 29 | 0 |
| **Missing** | **68 (33%)** | **29 (39%)** |
| Wrong event lines, first run | 5 of 188 | 2 of 61 |

The fresh sample was read after the first round of fixes. **On it, those fixes found one act more than the version before them (46 instead of 45).** Rules help the sentences they were written for and little else, as 5.15 found.

**Accusations**, first sample: of 21, 12 were marked in the narrative, 2 were listed under PLEASE CHECK and 7 were neither. "Unprofessionalism" is now listed too. The fresh sample had too few to count.

**Witnesses.** Nobody in the first sample was one. In the fresh sample there were 2, and **both were missed**: "witness" followed by a name in brackets, and "she did observe it through the window".

**What was wrong, and is fixed:**

| The story says (invented) | The report said |
|---|---|
| "I heard about a crash in which he rear ended a parked van" | *"He" reared.* In one real report, the officer who wrote it was said to have done it |
| "I got a call from Det. Clarke" | *Reporter got a call from Det.* |
| "Mr. Hale stepped off the curb and fell face first into the truck" | *Mr. Hale faced into the truck.* |
| "Sergeant Cole responded to the scene" | nothing: "responded" was taken for speech |
| "a strained hamstring" | *an alleged strained hamstring*: "to hamstring" was in the list of accusations |
| "The sergeant was enjoying her lunch" | *described as appearing to enjoy her lunch* |
| "charged with Disorderly Conduct", "Sector George", "RMP1234", "Bipolar" | four participants |
| "Mr. Hale was there. I searched the prisoner and he pushed me" | *Hale pushed Reporter.* "Prisoner" was not known as a person. Now the line says *"He" pushed Reporter.* |

Orders are now events ("I ordered him to leave"). Of 210 real reports read earlier, 206 came out the same. In the other four, false or cut lines were corrected and two orders were added; one line without a readable name was lost.

**Limits.** One city, scanned paper, one judge, and few complaints in the strict sense: most texts are statements taken by police or reports written by police.

### 5.20 When an AI model finishes the report

With the optional AI review on, the model's version *replaces* the rules' report. The check in between looked only for missing words, and ignored "not" and "did". So a model could turn "I did not hit Officer Smith" into "did hit", or add "Reporter had a knife", and the report showed it.

`factualreport/ai/guard.py` now compares the two versions sentence by sentence. The model's version is thrown away, and the report says why, if it:

- drops or flips a denial, or makes something uncertain certain
- changes who did what to whom, or states somebody else's claim as fact
- changes a number or a quotation
- adds words that are neither in the rules' report nor on a short list of reporting words (`NEUTRAL_WORDS`)

The model is told these rules too. Its notes are dropped if they misquote the report or suggest something new.

**Measured (2026-12-24)** by changing reports with a script, not with a real model. The final measurement used 60 real reports that were not used while writing the check:

| Harmful change | Reports | Rejected before | Rejected now |
|---|---|---|---|
| Fact added | 60 | 0 | 60 |
| Act added | 60 | 0 | 60 |
| Number changed | 60 | 4 | 60 |
| One denial flipped | 51 | 0 | 49 |
| "I" changed to "they" | 18 | 0 | 17 |
| Uncertain or attempted made certain | 4 | 0 | 4 |
| Somebody's claim stated as fact | 3 | 0 | 1 |
| Roles swapped | 3 | 0 | 3 |

| Harmless change | Reports | Wrongly rejected |
|---|---|---|
| Layout dropped | 60 | 0 |
| "Reporter states that" put before sentences | 60 | 10 |
| "I" written as "Reporter" | 60 | 4 |

Some of those 14 are sentences the script itself broke. After this measurement one rule was loosened: "Reporter denies that **he** hit anyone" is accepted.

**Limits.** It depends on the same small parser, so it is a guard and not a proof. Somebody else's claim can still slip through as fact. It has not been run with a real model: a model that rewords freely will be rejected more often than the 21 of 26 accepted in [`ai_review_eval.md`](eval/ai_review_eval.md), which was measured with the old check.

### 5.21 Two judges on new text

This is the measurement to trust for accusations. The lower figures in 5.13 come from smaller samples with one judge, or from text that had been read before.

240 complaints nobody had read, judged separately by two AI models, one of which did not know NTNRT. Both lists were locked before the single run. No human judged them.

| | Second judge (main figure) | Passages both marked |
|---|---|---|
| Marked as the reporter's claim | 108 of 264 (41%) | 85 of 195 (44%) |
| Listed under PLEASE CHECK | 51 (19%) | 45 (23%) |
| **Neither, no warning** | **105 (40%)**, range 34 to 46% | **65 (33%)**, range 27 to 40% |

The goal was 15%. Before the quality milestone the figures were 44% and 39%, so its rules help little on new text. Also, 44 of 103 entries under PLEASE CHECK (43%) accuse nobody. The judges agree on 97% of the sentences (kappa 0.83).

About half of what is missed are ordinary words in an unexpected form. The other half are phrases without any accusing word, which word lists cannot catch. Everything about the method: [two judges](milestones/two_judges.md).

**Measured again on 2026-12-25,** on 239 other complaints: **39%** (90 of 233, range 33 to 45%), and 30% of the passages both judges marked. The words and idioms added since the first test changed nothing: the code from before them gives the same result. Useless entries under PLEASE CHECK: 48 of 98 (49%). [Two judges again](milestones/two_judges_again.md).

**Since then,** a table of 33,036 word weights, learned from 2,399 complaints, adds entries to PLEASE CHECK. On the same complaints, each scored with a table that had not seen it, 24.7% of the second judge's passages are missed instead of 38.8%, and 18.4% instead of 31.1% of those both judges marked. Entries per report: 0.81 instead of 0.42, 48.3% of them useless. ([Accusation milestone](milestones/accusation_milestone.md)).

**Measured on new text on 2026-12-25,** 240 other complaints, second judge of another kind than the AI that made the marks for the table:

| | Rules alone | With the table | Goal |
|---|---|---|---|
| Missed, passages both judges marked | 31% | **17%** (range 12 to 23%) | 20% or less |
| Missed, second judge alone (the main figure above) | 39% | **24%** (range 19 to 30%) | |
| Useless entries under PLEASE CHECK | 35% | **45%** | 50% or less |
| Entries per report | 0.39 | **0.81** | 1 or fewer |

On 134 invented stories about the police, work and housing it helps little: 17% instead of 19% missed. It learned from complaints about banks. [Details](milestones/accusation_milestone.md#result-the-goals-are-reached).

## 6. Known gaps

### 6.1 Loaded words that are kept on purpose

NTNRT now keeps a loaded word if removing it would break the sentence or change what it says (5.4). So some stay in the neutralized text: "He became violent", "He kept threatening me", "He treated me like an animal".

Whether a word is safe to remove depends on the parse, so unusual grammar can still go wrong.

### 6.2 Accusations that still pass through

- **Repaired: outside the narrative it was worse.** The timeline and some other sections printed the reporter's sentence as written, so 69 of 117 accusations that the narrative marks stood there unmarked. Now the timeline uses the neutral wording, and exact words stand in quotation marks ([quality milestone](milestones/quality_milestone.md)). What the narrative does not mark is still unmarked in the timeline too.
- **In real bank complaints, about 1 in 4** accusations is stated as fact and not listed either (5.13). Usual reasons:
  - words broken by the source ("fo rced me", "malicious wa y") or misspelled in a new way ("corrrupt", "faulse")
  - run-on sentences that the small language model misreads
  - an offence named in passing ("evidence of fraud", "an apology for harassment")
- **About 1 in 4 accusations in the FrameNet test** are not marked, and about 1 in 7 are not listed under PLEASE CHECK either (5.7). Examples: "He obstructed justice", "He antagonized me", "He flouted the rules".
- **A word with two meanings.** "He manipulated the lever" becomes *He allegedly manipulated the lever*.
- **Passive without an accused person** ("I was raped", "I was harassed") stays as written on purpose (5.7).
- **Unusual grammar.** If the parse does not show that the narrator asserts it, the word stays.

### 6.3 Structure

- The denials section (5.3) leaves some denials out:
  - opinions about others ("They were not brutal"), which have their own section
  - sentences NTNRT withholds as unattributable, for example "I was never charged with any crime, which proves…"
  - refusals and inability ("I refused to answer", "I couldn't breathe"), and "He grabbed me without warning me"
- **True events are often missing.** In real narratives, about 1 in 3 is in neither list (5.15); in the test stories, about one in five is not under OBSERVED EVENTS. The usual reasons:
  - the small model misreads the sentence, above all long ones without commas
  - a thing acts, and NTNRT does not know it: "Both displays went blank"
  - the story is told in the present: "We notify Dispatch"
  - the act stands inside what somebody said or found out: "I looked online and found **they had deferred my loan**"

  Most of these sentences stand under SENTENCES WITHOUT A LISTED EVENT, in full and with a plain reason. Since 2026-12-25 every sentence that no other section shows is listed there ([events milestone, step 1](milestones/events_milestone.md#step-1-nothing-is-silent-result)). **It still does not show every missing act:** if a sentence tells of several and one of them is an event, the others can be missing without a word. Only about 1 sentence in 6 of the list tells of a missing act.

  **The count of missing acts is probably too low.** The author wrote the lists of acts, and they leave out smaller ones. Eight AI readers marked twice as many per report, though a good part of their marks is wrong ([events milestone, step 2](milestones/events_milestone.md#step-2-result-stop)).
- An observed event can be shorter than the sentence: "I **accidentally** hit Officer Lopez" is listed as *Reporter hit Maria Lopez.* The narrative keeps "accidentally".
- A day heading in the timeline applies until the narrator names another day. A remark such as "I never hit Robert" can therefore stand under a later day.
- A denied act can still appear as a line in the timeline, in the narrator's words.
- `observed_events` in the working data (`--format structured`) is not the report's OBSERVED EVENTS: it can hold loaded words and hearsay. Use `--format result`.
- `polarity` in the JSON can say `denial` for someone else's denial ("Officer Smith said I did not cooperate"). Use the `denial` field instead: it is `"reporter"` only for the narrator's own.
- `p43` (actor resolution) still replaces pronouns by its own, older rules.
- Some witnesses are not marked (5.18): "my sister saw it", because "it" may be a letter, and people another person mentions ("she said two children saw him").
- Two people with the same surname can be merged: "Officer Lane" and "Sergeant Lane" (5.19).
- In a scan or a hasty text, one missing comma can still give a wrong line (5.19).
- Results depend on the parse from `en_core_web_sm`, a small model. Unusual grammar can be misread.

### 6.4 The stress suite is a floor, not proof

`python -m stress_tests.runner` passes 17 of 17 and runs in CI. It passed 6 of 17 before. The 11 failures were:

| Cause | Cases |
|---|---|
| The suite searched sections that repeat the narrator's words on purpose, or expected wording the rules no longer use ("spoke loudly", "without stated cause") | 8 |
| Real bugs: "slammed" was never replaced (two cases), and observed events said "cop" | 3 |

The suite now checks only the observed events and the neutralized narrative.

### 6.5 Engineering

- The web UI saves narratives as plain, unencrypted files in `web/history/`. Git ignores the folder.

### 6.6 Not tested

- `--llm` with a real model.
- Real workplace or housing complaints. Police stories come from one city (5.19).
- Judging by anyone other than the author of the fixes.
- Languages other than English.

## 7. Where the documents and the code disagree

**Decided (2026-12-23):** whether a report identifies people is a choice made with the input. The project owner's words: "it will be a choice in input for NNRT". See 5.11.

**Decided (2026-12-24):** the two remaining rows were settled by reading what the code does and bringing the documents in line. Neither row changes the code.

| Document | Says | The code does | Decision |
|---|---|---|---|
| [`SCOPE_AND_ETHICS.md`](SCOPE_AND_ETHICS.md) §5 | Outputs must "remain first-person" | Observed events are third-person ("Reporter"); the narrative section is first-person | The document was wrong about the intent. The narrative section stays first-person; OBSERVED EVENTS names "Reporter" because a camera could not see "I". §5 of SCOPE_AND_ETHICS.md now says so. |
| [`road_to_pre_alpha.md`](milestones/road_to_pre_alpha.md) | Phases marked COMPLETE | Its own exit checklist is entirely unticked | The COMPLETE marks were premature. The phases stay marked COMPLETE as history; the unticked checklist at the end is the honest position, and the note at the top of the file now points here. Pre-alpha is not declared until that checklist is ticked. |

## 8. What to do next

In this order, because each step protects the next:

1. **Protect real narratives.** Use the clean report (5.11) for any real narrative that will be shared.
2. **Test real complaints about work or housing** (6.6). Finding accusations in another way than word lists is done (5.21).
3. **Decide how to find the events that are still missing** (5.15, 6.3). The [events milestone](milestones/events_milestone.md) tried to point at them with a small table. It missed its mark and is not built ([result](milestones/events_milestone.md#step-2-result-stop)). Open: whether a better test, with two independent judges, is worth it. More rules bring little, and a larger model costs too much (5.16).

## 9. Reproduce every number here

```bash
pip install -e ".[dev]"
```

```bash
NTNRT_REQUIRE_NLP_MODEL=1 pytest tests/
```

Result on 2026-12-25: **2936 passed, 25 skipped**. Eight of the skipped tests cover sections or legacy behaviour that no longer exists, and two golden cases define no diagnostics to check. Fourteen tests of the Platform need a running Redis server, and one only runs to write new expected texts.

```bash
python -m stress_tests.runner
```

```bash
mypy ntnrt/ factualreport/
```

To see the original failures, check out `c1860fd` and run the sentences from section 3.1.
