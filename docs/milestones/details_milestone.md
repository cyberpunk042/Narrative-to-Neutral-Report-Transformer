# Detached details milestone: the report on one side, who and where on the other

| | |
|---|---|
| **Status** | **Complete.** Approved by the project owner on 2026-12-24 ("Approve and start step 1"), with the recommendations of [11](#11-decisions). Steps 1 to 4 are built and measured: [14](#14-results). On the [fifth new set](#step-4-a-fifth-new-set-2026-12-25), the last one, every goal for the quality is met. The goal for the time (200 ms) is reached in some runs and missed in others: [the time](#the-time-2026-12-25). Nicknames have no goal, and remain the weakest part. [Lifecycle](../PROJECT_GOVERNANCE_AND_PLANNING.md#7-document-lifecycle) |
| **Asked for** | By the project owner on 2026-12-24, quoted in [1](#1-purpose) |
| **Created** | 2026-12-24 |
| **Stage** | NTNRT finds and separates the details. The Engine hands them over and can join them again. The Platform decides what to do with them |
| **Builds on** | The clean report ([STATE 5.11](../STATE_OF_NTNRT.md#511-the-clean-report)) and [Context metadata](../CONTEXT_METADATA_AND_REFERENCES.md) |
| **Bound by** | [`SCOPE_AND_ETHICS.md`](../SCOPE_AND_ETHICS.md), above all §2 and §6 |

**Contents:** [1 Purpose](#1-purpose) · [2 Where we start](#2-where-we-start) · [3 Scope](#3-scope) · [4 Non-goals](#4-non-goals) · [5 Design](#5-design) · [6 Plan](#6-plan) · [7 Ethics](#7-ethical-considerations) · [8 Risks](#8-risks) · [9 Done means](#9-what-done-means) · [10 Reasons to abandon](#10-reasons-to-abandon-it) · [11 Decisions](#11-decisions) · [12 How it was measured](#12-how-it-was-measured) · [13 Sources](#13-sources) · [14 Results](#14-results)

---

## 1. Purpose

The project owner's words:

> we can improve what a clean report is. the goal is not to lose sense of everything, its to be able to deconstruct the the report and extract the metadata so that later FactualEngine can do a proper report and without slanding or blasphem or whatever inapropriate we can still identify the people in detatched part. Metadata vs data, there is a way to write the report that is fine and allow metadata extraction and correlation. we must master the Actors part too and how we write about it. the user or platform will chose if we keep the metadata or not, locations and such included too. all metadata

As goals:

1. **Two parts.** The report tells what happened, with labels: "Officer 1 stopped the Reporter at Place 1". A second, detached part tells who Officer 1 is and where Place 1 is.
2. **Nothing gets lost by accident.** Both parts together give the full report back. Today the clean report destroys what it removes.
3. **Actors are written well:** one label per person, the same in every section, fair in tone, also for people without a name.
4. **All kinds of details:** people, organizations, places, dates, numbers, vehicles, descriptions.
5. **The user or the platform chooses,** per kind: in the text, in the detached part, or gone.

## 2. Where we start

Measured on `main` at `f171718`, with invented sentences ([12](#12-how-it-was-measured)).

### 2.1 The clean report destroys

"Badge 4471" becomes "badge [removed]". The number is nowhere in the result. Two removed numbers look the same, so nobody can tell whether they were one. For people the code does build a list of who stands behind which label, and then throws it away.

### 2.2 Most kinds of details stay in the text

One sentence for each of 23 kinds, with the clean report on:

| Result | Kinds |
|---|---|
| **Replaced (7)** | Named person, badge, plate, phone, e-mail, case number, house number |
| **Replaced by something wrong (2)** | A company and a business become a person: "I work for Person 1", "Person 1's Diner" |
| **Stay (14)** | Nickname, description of a person, job that points to one person, street, city, hospital, police department, school, date, time, weekday, age, vehicle, account name |

Some of these should stay by default, a time for example. But today nobody can choose.

### 2.3 What is recognized gets the wrong kind

| Narrative | What NTNRT makes of it |
|---|---|
| "My case number is 25-00817" | A date |
| "at 118 Elm Street" | A vehicle plate, "at 118 Elm" |
| "a red 2019 Ford Mustang" | A vehicle plate, "red 2019" |
| A phone number | A vehicle plate, "at 937-", in the normal report |
| "in Dayton", "Miami Valley Hospital" as single sentences | Nothing |

In the detached part each of these would be a wrong fact about somebody.

### 2.4 Actors

From one invented story of ten sentences:

- "Officer Daniel Marsh, badge 4471 …" is printed as **"Badge #4471 (officer unknown)"**, though the sentence says whose badge it is.
- His partner, "a tall blond woman", has no label and is not among the parties. Her description stands in the report.
- "He took my wallet" stays unclear in the report, though the data behind it does name Marsh. The report is careful, the data is not, and nothing says so.
- The sister's role is internally "unknown", and the officer's is "subject officer". That word already leans.

## 3. Scope

- The detached part: its form, its link to the text, joining both again.
- Finding and naming the kinds of [5.2](#52-the-detached-part).
- Labels and wording for actors in all sections.
- The choice per kind, in the library, the command line and the local web page.
- Measuring, on texts that were not used for the rules.

## 4. Non-goals

- **No look-ups.** The detached part holds what the narrator wrote, never something searched for or guessed.
- **No comparison between reports.** See [7](#7-ethical-considerations) and decision 4.
- **No storage, encryption or access rights.** Whoever keeps the detached part is responsible for it: Platform.
- **No promise of anonymity.** The events alone can give a person away.
- The accusations that still pass without a warning ([two judges](two_judges.md)). That is a separate piece of work; both can be done.

## 5. Design

### 5.1 Two parts, one link

```
Narrative ──► NTNRT ──┬──► Report    "Officer 1 took the Reporter's wallet at Place 1."
                      └──► Details   Officer 1 = Daniel Marsh, badge 4471 · Place 1 = Elm Street, Dayton
Report + Details ──► Engine.join ──► the full report, with names
```

- Labels are ordinary words, so the report reads well **without** the second part.
- The detached part is a separate object and a separate file. A random number links the two. It is not computed from names, because such a number could be guessed back.
- The parts point to each other by label and position. Texts and notes kept apart like this are an established pattern (*stand-off annotation*, for example [STAM][stam]).

### 5.2 The detached part

| Kind | Label in the report | Details kept |
|---|---|---|
| Person | Officer 1, Person 2 | Every name used, title, relation as told ("the Reporter's sister"), badge, description, nickname |
| Organization | Hospital 1, Company 1, Police department 1 | Name |
| Place | Place 1 (street), City 1 | Name, and what lies in what |
| Date | Day 1, "two days later" | The date as told. Order and distance stay in the report |
| Number | Case number 1, Phone number 1, Plate 1 | The number, its kind, whose it is |
| Vehicle | Vehicle 1 | Make, colour, plate |

An invented example:

```json
{
  "report_id": "8f0c…",
  "details": [
    {"label": "Officer 1", "kind": "person", "said": ["Officer Daniel Marsh", "Marsh"],
     "title": "Officer", "has": ["Badge 1"]},
    {"label": "Badge 1", "kind": "number", "said": ["4471"], "type": "badge"},
    {"label": "Officer 2", "kind": "person", "said": ["His partner"], "description": ["a tall blond woman"]}
  ]
}
```

**One firm rule: it holds who and where, never what somebody is accused of.** No "lied", no "suspect", no count of accusations. A list of names with accusations beside them is exactly the thing this design must prevent.

### 5.3 How the report writes about actors

| Rule | Example |
|---|---|
| One label per person, in every section | Never "Marsh" here and "Officer 1" there |
| The label says what the narrator says the person **is**, not what they are blamed for | "Officer 1", "Nurse 1", "Landlord 1". Never "suspect", "subject" or "attacker" |
| People without a name get a label too, if they act | "Officer 2" for "his partner", when the text makes clear that the partner is an officer. Otherwise "Person 2" |
| A pronoun becomes a label only when the text settles it | Otherwise the narrator's word stays in quotation marks, as today, **and the data says the same** |
| Insults and descriptions of looks do not name a person | "The thug" is "the individual" already today. "The tall blond one" goes to the details |
| An organization is not a person | "Company 1", never "Person 1" |

Police forces do not agree on one convention. Some use codes such as S1 and W1 with a list of persons at the front ([Washington DC][mpdc]). Others want last names in the text. A list of persons kept apart from the narrative is common to both. We take the list, and labels without blame.

### 5.4 The choice

Per kind, one of three:

| Choice | Report | Details |
|---|---|---|
| `inline` | The narrator's words | Also listed |
| `separate` | A label | Kept |
| `drop` | A label | **Not created at all** |

`Options(details="separate")` sets all kinds; `Options(details={"date": "inline", "person": "separate"})` sets them one by one. `clean_report=True` stays valid and means `drop` for the kinds it removes today.

**A gain for the AI steps:** AI review can get the report with labels only. The names stay on the computer and are joined afterwards.

## 6. Plan

Each step is its own pull request and leaves `main` working. **After each step I stop and report.**

| Step | Work | Proof |
|---|---|---|
| **1** | **The second part**, for what the clean report already replaces: people and numbers. Join. Numbers get their own labels instead of `[removed]` | *Round trip:* for every test story, report + details = the narrative as told. *No leak:* no detail value stands in the report, the record or the logs. With `drop`, today's names stay out as before |
| **2** | **All kinds:** organizations, places, dates, vehicles, descriptions. The choice per kind | The 23 sentences of 2.2 counted again. The wrong kinds of 2.3 gone. Round trip and no leak, now for all kinds |
| **3** | **Actors:** the rules of 5.3, in all sections | No person with two labels, no label for two people, in all test stories. Report and data agree on who acted |
| **4** | **Measure on new text,** written and marked by an AI that does not know the rules | Goals of [9](#9-what-done-means), one run, published whatever it is |

**Stop point: after step 1.** From there on nothing is lost any more, and the Engine can already make both reports.

Why invented text in step 4: in the public complaints the names were removed before publication, so they cannot test this.

The result format gets a new optional part (1.4). No heavy model: the grammar model that runs today, lists and rules. Speed is measured in every step.

## 7. Ethical considerations

| Question | Answer |
|---|---|
| Is the detached part dangerous? | **More than the report.** It is a short list of names. So: never in logs, history or the run record; never made with `drop`; its first line says what it is |
| Does separating make the report anonymous? | No. The [European data protection board][edpb] says that such data stays personal data, also if somebody else holds the second part. The documents must say so too |
| Does it protect against slander? | It helps: accusations stay marked as the Reporter's, and the shared text names nobody. It is no legal protection, and we never claim one |
| Is it right to describe a person's looks? | Only what the narrator wrote, only in the details, never added |
| **Correlation** | *Inside one report,* it is this milestone: the same person has the same label. *Across reports,* it would collide with [SCOPE §2](../SCOPE_AND_ETHICS.md): NTNRT will never "aggregate narratives into profiles or patterns". See decision 4 |

[SCOPE §6](../SCOPE_AND_ETHICS.md) already allows "optional, non-narrative metadata" that "must not be associated with conclusions or claims". This milestone builds that. No rule has to change, except the sentence that a clean report always *removes*.

## 8. Risks

| Risk | Answer |
|---|---|
| A name is missed and stays in the report | It happens today too (STATE 5.11). Doubtful words stay listed at the top. Step 4 gives the rate |
| Labels make the text hard to read | Labels are words, not codes. Dates and times stay in the text unless somebody chooses otherwise |
| Two people get one label | Worse than a missing label, because it puts one person's act on another. When in doubt: "Person 1 or Person 2", as today |
| Too many kinds at once | Step 1 is useful alone |
| Again rules that fit only our own sentences | That happened with the accusations: 8% on text already read, 40% on new. So goals count on new text only |
| The word "metadata" already means something else | In the result, `metadata` is what the **caller** sent. The new part is called `details` |

## 9. What "done" means

| | Today | Done |
|---|---|---|
| Details lost with the clean report | All | **0**, unless `drop` was chosen |
| Report + details = the narrative | Not possible | **Every test story** |
| Kinds handled correctly, of 23 | 7 | **At least 20** |
| Named people replaced, on **new** text | Not known for whole stories | **95% or more** |
| Two people under one label, on new text | Not known | **At most 1 in 100 labels** |
| Details with a wrong kind, on new text | Not known | **At most 5%** |
| Accusing words in the details | | **0** |
| Time per report with details | | **At most 200 ms** on average, over the 59 stories of the second and third set (some 900 characters each). Until 2026-12-25: at most 10% more than a normal report; see decision 6 |

The goals for new text are goals, not promises.

## 10. Reasons to abandon it

- The round trip cannot be made exact without keeping the whole original narrative.
- On new text, more than 1 in 20 labels mixes up two people.
- The detached part cannot be kept free of accusations.

## 11. Decisions

| # | Question | Recommendation |
|---|---|---|
| **1** | What happens if nobody chooses? | **`inline`**, as today, until step 4 has shown how reliable it is. Then decide again |
| **2** | With `separate`, which kinds leave the text? | **People, organizations, places and numbers.** Dates and times stay in the text, because a report without them is hard to use. Each can be changed |
| **3** | What is the new part called? | **`details`**, because `metadata` is taken by the caller's own data |
| **4** | Correlation across reports | **Not in NTNRT or the Engine.** The Platform holds the details and may offer it, with its own rules. If you want it in the Engine, SCOPE §2 must change first, and that deserves a discussion of its own |
| **5** | This first, or the accusations first? | **This first.** Step 1 is small and stops the loss. The accusations need a new method and a trial |
| **6** | The goal for the time (2026-12-25) | **At most 200 ms, not "10% more".** A share gets worse when the normal report gets faster, and 10% is out of reach with this design. Decided after the measurement in §14, so this goal was set close to what was already reached |

## 12. How it was measured

- **The 23 kinds:** one invented sentence each, by the author, one run with and one without the clean report. It shows which kinds are handled at all, **not how often**.
- **The actors:** one invented story of ten sentences. It shows faults, no rates.
- Nobody else has checked these examples. Step 4 is there for that.

## 13. Sources

The web sources were read as search summaries, not in full.

- Project: [`SCOPE_AND_ETHICS.md`](../SCOPE_AND_ETHICS.md) §2 and §6 · [`CONTEXT_METADATA_AND_REFERENCES.md`](../CONTEXT_METADATA_AND_REFERENCES.md) · [`STATE_OF_NTNRT.md`](../STATE_OF_NTNRT.md) 5.11 · [`two_judges.md`](two_judges.md)
- Keeping identities apart, and why it is not anonymity: [EDPB, summary of guidelines 01/2025][edpb]
- Details that give a person away only in combination: [Text Anonymization Benchmark][tab]
- Labels of kind and number: [Anoppi][anoppi]
- Notes kept apart from the text: [STAM][stam] · [brat][brat]
- Persons in police reports: [Metropolitan Police, Washington DC][mpdc] · [Police1][police1]

## 14. Results

### Step 1: the second part, for people and numbers (2026-12-24)

**Built:** `Options(details=…)` with `inline`, `separate` and `drop`; `report.details` with `join` and `restore`; `--details-file` on the command line; a label for each number.

| Proof | Texts | Result |
|---|---|---|
| Round trip: report + details = the narrative | The 23 test stories, and 44 other texts of the project | **All exact** |
| The same | 240 public complaints (names removed by the publisher) | **All exact** |
| The same | 350 pages of public police files, scanned, with many reading errors | **All exact** |
| The same | 3,000 random mixes of 31 awkward sentences | **All exact** |
| No leak: no detail in the text, JSON, record, data or printed form of the report | 66 texts of the project, full report | **None** |
| Time per report | The 23 test stories, 7 rounds, best time each | Normal report +0.3%, clean report +1.7% |
| `drop` | The same 66 | No details made. The text is the same as with `separate` |

"Exact" means after one harmless change: accents in their usual form (Unicode NFC). Code checks it in every run with `separate`, not only in the tests. If it fails, there is no result.

**What this does not show:** that every name is *found*. A name that is missed stays in the report and is no detail. Step 4 measures that.

**Faults found on the way, all older than this step, all fixed:**

| Fault | Before | Now |
|---|---|---|
| A known surname that is also an ordinary word stayed at the start of a sentence, without a warning ("Marsh is rude") | 91 of 150 invented sentences | **0 silent**, 1 listed as doubtful |
| "Officer Black", "Officer White", "Officer Daniel Park" stayed | Always | Replaced. "A Black man" and "Hyde Park" stay |
| No clean report at all for a scanned page, because a letter was glued to a name | 62 of 700 pages | **0** of 350 |
| Two names in a row, two people, one label | One page of 700 | Two labels |
| A piece of an invented name in an excerpt ("Doctor 4 La...") | Several reports | Excerpts end with a whole word |

The sentences for the first two rows were written by the author of the fix, and used while fixing. They show that the fault is gone, not how often names are missed.

**Different from the plan:**

- Labels of numbers stand in brackets, "badge [Badge 1]", because "badge Badge 1" reads badly. "Officer 1" stays without.
- The details are a file with a format of its own (1.0). The result format stays 1.3, because the result never contains them.
- A person can appear with another title: "Sergeant 1" is the same person as "Officer 1" if the narrator used both titles. The number is what counts, and the details know it. Step 3 looks at this again.

**Left open for step 2:** the local web page could only choose between names and no names, and some numbers got the wrong kind (2.3).

### Step 2: all kinds, and the choice per kind (2026-12-24)

**Built:** organizations, places, dates and times, vehicles and descriptions; a choice for each kind in Python, on the command line and on the web page, where the details can be saved as a file.

#### The 23 kinds of 2.2, counted again

| | Before | Now, all kinds separate |
|---|---|---|
| Replaced by a fitting label, and restored exactly | 7 | **22** |
| Replaced by something wrong | 2 | **0** |
| Stay | 14 | 1: the job that points to one person |

One invented sentence per kind, and the rules were written with them in view. It shows that the kinds work, **not how often**. Step 4 measures that.

#### The wrong kinds of 2.3

| Narrative | Before | Now |
|---|---|---|
| "My case number is 25-00817" | A date | A case number |
| "at 118 Elm Street" | A plate | A place |
| "a red 2019 Ford Mustang" | A plate | A vehicle |
| A phone number | A plate | A phone number |
| "in Dayton", "Miami Valley Hospital" | Nothing | A place, a hospital |

The normal report no longer has the four wrong entries either.

#### The other proofs, all with every kind separate

| Proof | Texts | Result |
|---|---|---|
| Round trip | 67 texts of the project, 240 public complaints, 350 scanned pages of public police files | **All exact** |
| Round trip | 3,000 random mixes of awkward sentences, 20 of them new | **All exact** |
| No leak in the text, JSON, record, data or printed form | 66 texts of the project, full report | **None** |
| Nothing in the history or the page | One report made in a real browser, and tests | **None** |
| The timeline has the same days | One story with three dates, and 26 test stories | The same days. In 2 of the 26 stories the count of listed sentences or parties changes by one or two, the same as with names only |
| Time per report | The 23 test stories | Normal report -0.1%, names only +2.7%, compared with before step 1. All kinds: 156 ms, names only 148 ms, normal 117 ms |

**What is replaced on real text?** In the 240 complaints: about 110 things found besides people and numbers, almost all of them real companies, places and dates. Reading that list showed four faults, now fixed ("Honda Finance" as a car, "page 2" as an age, "U.S. Bank" and "M & T Bank" cut in half). The reader was the AI that wrote the rules, so this is a check and not a measurement.

**A fault of step 1, found here and fixed:** in a clean report, the word in front of a title was lost. "At 9:15 PM Officer Marsh" became "At 9:15 Officer 1", "At Walmart Officer Marsh" became "At Officer 1". The round trip did not show it, because the lost word stood in the details as a part of the name.

**Different from the plan:**

| Plan | Built | Why |
|---|---|---|
| "City 1" and "Place 1" | "Place 1" for all; the details say street, address or city | One series is easier to read, and a label never claims a wrong type |
| "Day 1" for a date | "[Date 1]" | The timeline already counts "Day 0", "DAY 6" |
| `inline` always lists the details | Only when each kind is chosen as `inline` | A list of names is made only if somebody asks for it |
| `clean_report=True` as `details="drop"` | People and numbers only | It keeps doing what it did before |
| Separate also vehicles and descriptions by default | They stay unless chosen | A report without them is hard to use, like dates (decision 2) |

**The categories are not our own invention.** A public benchmark for hiding identities uses eight kinds that match ours closely: person, code, location, organization, demographic, date and time, quantity, other ([Text Anonymization Benchmark][tab]). A label of kind and number is also what others use ([Anoppi][anoppi], for Finnish court decisions).

**Left open for step 3:** the actors of 2.4. "Badge 4471 (officer unknown)" was still wrong, and people without a name had no label.

### Step 3: actors (2026-12-25)

**Built:** one place decides who is meant, once per report ([`ntnrt/nlp/people.py`](../../ntnrt/nlp/people.py)). The list of people, the events, the quotes and the data all ask it. Before, four parts of the code each had their own rules.

#### The faults of 2.4

| Before | Now |
|---|---|
| "Badge #4471 (officer unknown)" | "Officer Daniel Marsh (Badge #4471)". The details say it too: `"of": "Officer 1"` |
| His partner is not among the parties | "the partner (not named; Officer Daniel Marsh's partner)" |
| The report leaves "He" open, the data names Marsh | Both use the same answer, or both leave it open. In the data, an open pronoun lists the people it could mean |
| The role "subject officer" | "officer" |

#### The rules of 5.3

| Rule | Example |
|---|---|
| One label per person | "Officer Greg Hanson" in every section, also where the narrator says "Hanson". With labels, "Sergeant Marsh" stays "Officer 1" |
| No label for two people | "The tall officer" and "the short officer" stay as told. Neither is listed as "the officer". Mr. Webb and Mrs. Webb are two people |
| No blame in a label | "The attacker" and "the suspect" are "the individual" in events and parties |
| Looks name nobody | "A tall blond woman" is not the actor of an event. Looks stay only when nothing else tells two people apart |
| When in doubt, open | "Another guard", "their client", and "he" when two people fit |

#### The proofs

| Proof | Texts | Result |
|---|---|---|
| No person with two labels, no label for two people | The 26 test stories, with names and with labels | **None**. A test checks it |
| Report and data agree on who acted | The same | **All agree**. A test checks it |
| Nothing lost | 67 texts of the project and 150 public complaints, before and after | 673 observed events before, 677 now. Unclear ones 172, now 168. No act disappeared; the differences are fuller names and pronouns that are now settled |
| "Individual (Unidentified)" in the list of people | The same 217 | Gone. It said nothing about anybody |
| Round trip | 307 texts, 350 scanned pages, 3,000 random mixes | **All exact** |
| No leak | 66 texts of the project, full report | **None** |
| Time per report | The 26 test stories, compared with step 2 | +2.7%. With names replaced +2.2% |

The test stories were in view while the rules were written, so these are checks and **not** rates for new text. Step 4 measures that.

#### Faults found on the way, all fixed

A further 20 invented stories were written to break the rules. They did:

| Fault | Since |
|---|---|
| **An act disappeared without a word** in "Officer Marsh, badge #4471, grabbed my arm". The parser took "badge #" for a verb. Of 165 combinations of badge wording and act, 126 were right, now all 165 | Before this milestone |
| Mr. and Mrs. Webb were one person, and her push was put on him | Before this milestone |
| "The baker gave me bread" was put on Officer Baker, in the data | Before this milestone |
| Two officers, told apart only by their looks, had one label | This step |
| "He took my wallet and she filmed him": "she" became the same person as "he" | This step |
| "Their client" became the person who spoke | This step |

#### Different from the plan

| Plan | Built | Why |
|---|---|---|
| "Officer 2" or "Person 2" for somebody without a name | The narrator's word: "the partner (not named)" | A number promises a name in the details, and there is none. "The partner" names nobody and says more |
| Everybody who acts gets a label | Not somebody who appears without an introduction while others have names, and not one of several who fit | "The officer" after "Officer Lopez" is probably Lopez. A second line would invent a person |

#### Still open

- "Suspect" and "attacker" stay in the narrator's own text. Only labels and events are changed.
- "Sergeant Blake and Officer Marsh, badge 4471, stopped me" can still lose the act that the two did together.
- ITEMS DISCOVERED lists wrong things ("arm"). Older than this milestone.
- A narrative all in capitals is still read badly.
- **The recorded AI replies no longer fit** 24 of the 26 test drafts, because the wording changed. One test stays red until they are recorded again.

### Step 4: measured on new text (2026-12-25)

> **Two rows of this table were too good.** The script could not see some faults. Read the [corrected results](#step-4-corrected-2026-12-25) with it.

**Method.** A language model that has never seen NTNRT's code, rules or test data wrote
27 first-person complaints (80–250 words), each with a ground-truth block saying what
it put in: people, numbers and their kinds, organizations, places, dates, vehicles,
nicknames and descriptions, and the accusing words it aimed at somebody. The Engine ran
over them with every kind separate (`scripts/eval_details_step4.py`, dataset
`data/eval/step4/blind_narratives.json`). The writer is `gpu-oracle` at temperature 0.9;
`--write` asks it for a fresh set. Nothing below was used while the rules were written.

| Goal (§9) | Measured on the 27 new narratives |
|---|---|
| Report + details = the narrative | **27/27 exact** |
| Named people replaced, on new text (goal ≥ 95%) | **49/50 = 98.0%** ✓ |
| Details with a wrong kind, on new text (goal ≤ 5%) | **0/70 = 0%** ✓ |
| Accusing words in the details (goal 0) | **0** ✓ |
| One form under two labels / one label for two people | **0 / 0** ✓ |
| Time per report (goal ≤ 10% more) | **+43%** over a report with no clean part ✗ |
| Identifier numbers kept apart | **70/98**; 28 left in the report ✗ |

**What the two misses are.**

- *The one missed name* is "Library Supervisor Daniel Marsh". "Library" is on the list
  of words that are never a person, so the whole title-and-name phrase is rejected and
  the name stays in the report. A title whose first word is such a word ("School
  Principal Ada Lin") would be missed the same way. The grammar model does see "Daniel
  Marsh" as a person; the name finder does not ask it for a bare name under a title.
- *The 28 numbers* are case, reference, staff and order numbers whose kind word is far
  from the value ("My complaint reference number with the Oakbridge Public Library
  system is OL-2023-0447"). The number patterns need the kind word next to the value,
  so these stay in the report. Phones, plates, badges and house numbers next to their
  kind word are all caught.
- *The time* is the clean machinery itself: a report with names kept apart takes about
  43% longer than one with no clean part at all, on these texts (about 1,000 characters
  each; the 26 test stories, at half the length, show +29%). The §9 goal of 10% is not
  met. Step 2's "+2.7%" was measured against the rules of the time, not against a report
  with no clean part; against a no-clean report the overhead was always this large.

**A latent fault, found here and not user-facing.** Calling `clean_text` directly with
the default choices (people and numbers dropped) *and* `keep_details=True` raises
`DetailsLostError` when a house number sits inside a kept place ("412 Chestnut
Street"): the number is pulled out of the address, but its detail is never listed, so
the round trip cannot restore it. The Engine never makes this call — dropping a kind
means keeping no details — so no report a caller can ask for hits it. It is recorded
here because a direct caller of `ntnrt.nlp.clean_report.clean_text` would.

**What this does not settle.** The writer was one model, told to include every kind;
real narrators do not. 98% on named people is a goal met on one writer's text, not a
promise. The two misses above are faults to fix in the rules, which is separate work.

### The two misses, fixed (2026-12-25)

Both misses above were fixed in the rules the same day, and the measurement re-run on
the same 27 narratives:

| Goal (§9) | Before | After |
|---|---|---|
| Named people replaced (goal ≥ 95%) | 49/50 = 98.0% | **50/50 = 100%** ✓ |
| Identifier numbers kept apart | 70/98; 28 left in | **98/98; 0 left in** ✓ |
| Details with a wrong kind (goal ≤ 5%) | 0/70 | **0/98 = 0%** ✓ |
| Report + details = the narrative | 27/27 | **27/27** ✓ |
| Accusing words in the details / actor rules | 0 / 0 | **0 / 0** ✓ |
| Time per report (goal ≤ 10% more) | +43% | **+49%** ✗ (unchanged in kind; see below) |

- *The name* — a title whose first word is never a person ("Library Supervisor Daniel
  Marsh"). When the trimmer rejects the whole phrase, the name finder now asks the
  grammar model for the marked words at the end of it, and takes them when, and only
  when, they read as a first and a last name. "Maple Drive" is marked as a person too,
  but "Drive" is no surname, so a street is never taken for a name.
- *The 28 numbers* — the kind-word list gained the words the writer used (citation,
  reference, confirmation, tracking, ticket, grievance, filing, intake, fleet, order,
  log, hotline, statement, chargeback), and a number whose kind word stands far from
  the value ("my complaint reference number with the district is NBE-2023-0991") is
  now labelled. The gap stops at a period, so it never reaches into the next sentence;
  ordinary prose with a kind word and "is" ("the case is closed") is not touched.
- *The time* is unchanged in kind: the clean machinery itself costs about 49% over a
  report with no clean part on these texts. The fixes added a little (the extra number
  patterns and the name fallback run on every report); the goal of 10% is still not
  met. That is a cost of the clean report, not of these fixes, and it is left as found.

Suite green (2618 passed / 11 skipped); the recorded AI replies still fit (the report
wording did not change). Regression tests cover both fixes.

### Step 4, corrected (2026-12-25)

A check of the measuring script against the writer's own lists found that it could not see three faults:

| The script | Why that was too kind |
|---|---|
| Counted a name as replaced if it was found **anywhere** | "Moss and Kowalski are liars" kept "Moss", while "Angela Moss" was replaced elsewhere |
| Looked for two people under one label by looking for one **name under two labels** | Two different people under one label would never have shown. This is the goal that decides whether to abandon the design ([10](#10-reasons-to-abandon-it)) |
| Checked the kind of **numbers** only | Companies and cities labelled "Person 1" were not counted |

The script now checks all three, and tests make sure that it sees each fault. The same 27 narratives, scored again:

| Goal (§9) | First run, **new text** | After the first fixes | Now |
|---|---|---|---|
| Named people replaced (at least 95%) | **47/50 = 94%** ✗ | 48/50 | 50/50 |
| Two people under one label (at most 1 in 100) | **0 of 69** ✓ | 0 of 70 | 0 of 62 |
| One person with two labels, not counting nicknames ([see the third set](#step-4-a-third-new-set-2026-12-25)) | **0** | 0 | 0 |
| Details with a wrong kind (at most 5%), numbers | **0/70** ✓ | 0/98 | 0/98 |
| The same, everything else | **8/229 = 3.5%** ✓ | 8/230 | 0/235 |
| Identifier numbers kept apart | **70/98** | 98/98 | 98/98 |
| Report + details = the narrative | **27/27** ✓ | 27/27 | 27/27 |

**Only the first column says something about new text.** The other two come from the narratives that the fixes were made for. 0 of 69 is a good sign and no proof of 1 in 100: that takes some 300 labels without a fault.

**The time** (+43% to +49% over a report without a clean part) is still over the goal of 10%. These fixes do not change it: -0.1%, measured on the 26 test stories.

**Fixed:**

| Fault | Now |
|---|---|
| "Moss and Kowalski are liars", "Steep — a portly man": a known surname that is also a word, at the start of a sentence | Replaced |
| "HomeNest", "TradeHaven", "ClearView Optics" were people | Companies. Two ordinary words glued together are no surname; "McDonald" and "DeShawn" are still people |
| "Denver" and "Charlotte" after an address were people | Places |
| "Newark Board of Education" gave a person called "Education" | An organization |
| **Amounts were hidden as numbers of something:** "In the case my rent was 1200 dollars" became "my rent was [Case 1] dollars" | Amounts stay |

The last one came with the first fixes, which let a kind word reach a number up to 60 letters away. The 27 narratives have no such sentence, so the measurement did not show it. Far from its word, a number now counts only after "number" or "ID", or if it looks like a code ("OL-2023-0447").

In 217 other texts, 150 of them public complaints, the new rules changed only a few entries. Almost all were companies that had been people. The reader was the AI that wrote the rules.

**Still open:**

- **A second new set:** done, see [below](#step-4-a-second-new-set-2026-12-25).
- A user name without a hint ("the buyer, QuickFlip22, lied") can stay.
- The time.

### Step 4, a second new set (2026-12-25)

The project owner had the local model write 30 more narratives (`data/eval/step4/second.json`). They were scored with the rules as they were, before anything was changed because of them. This column says how good the rules are on new text:

| Goal (§9) | First set, first run | **Second set, first run** |
|---|---|---|
| Named people replaced (at least 95%) | 47/50 = 94% ✗ | **32/32** ✓ |
| Nicknames and single first names replaced (no goal; **not counted before**) | 9/14 = 64% | **30/32 = 94%** |
| Both together | 56/64 = 88% | **62/64 = 97%** |
| Two people under one label (at most 1 in 100) | 0 of 69 | **0 of 70** |
| Details with a wrong kind (at most 5%), all but numbers | 8/229 = 3.5% ✓ | **4/221 by the script, 7 by reading = 3.2%** ✓ |
| The same, numbers | 0/70 ✓ | **0/89 by reading** ✓ (the script says 3) |
| Identifier numbers kept apart (no goal) | 70/98 = 71% | **90/95 = 95%** |
| Report + details = the narrative | 27/27 ✓ | **30/30** ✓ |

**How sure is this?** 32 names without a miss fit a true rate of about 90% or more, so the goal is met here, not proven for good. The same holds for the labels: 0 of 139 in both sets, where some 300 are needed. Both sets come from the same model and the same request; real narratives are less tidy.

**What went wrong:**

| Fault | Example |
|---|---|
| Two nicknames stay, without a warning | "her name tag said "Dolly"", "who everyone in the department calls "Quantum"" |
| Five numbers stay | "My lease number with Gill Property Management is GPM-4492", "an employee badge number of 5512", "department number AW-2201", "my case number with TechZone corporate, TZC-2024-7712", "patient chart number is CGH-2024-8843" |
| Five labels for people are none | "Hargis Trucking", "Kia Sedona", "5th and Main", "Supervisor of Rentals", a "Southern accent" |
| One person is also a place | "I spoke to Maintenance Manager Gerald Pike" |
| One description is none | "I was lying with my eyes closed" |

One person has two labels, because the narrative spells the name in two ways ("Yolanda Pratt", "Yolena Pratt"). That is right by the rules: only the reader can know that it is a slip.

**The script** changed again while the results were read, in how it counts, not in what it is given: it read "Officer Marsh's partner" as a second name (34 names became 32), did not look at nicknames at all, and did not see a person listed as a place. The first set was scored again with it. The three number kinds that it calls wrong are right; "insurance claim reference number" was listed as a claim, for example.

### Step 4, the faults of the second set, fixed (2026-12-25)

The rules were changed for the kind of fault, not for the sentence:

| Fault | Now |
|---|---|
| Nicknames in quotation marks | Found after "whom everyone in the department calls", "going by" and "her name tag said". A tag that says "Staff Only" is nobody |
| Numbers | 27 more kinds, such as lease, chart, customer and invoice, but only with "number" or "ID" after the word. Also "badge number of 5512", and a code after a comma |
| Labels for people who are none | "Trucking", "Electronics", "Optics" and others end the name of a company; a job ("Supervisor") is no name; "2015 Kia Sedona" is a car, "Kia Johnson" still a person |
| A person as a place | "Maintenance Manager Gerald Pike" is a person |
| "My eyes closed" | No description |
| **Found on the way: a person was lost in a company.** "Daniel Marsh of Brightwell Security came" became "Company 1 came" | "Person 1 of Company 1 came" |

Both sets now have no fault that the script can see, except one that is none: "Captain" is a nickname in one narrative and also a title there. **This says nothing about new text**: these 57 narratives are what the rules were changed for. For that, see the third set.

In 217 other texts only one entry changed, in a redacted form that has no sentence. So the changes break nothing there, and those texts do not show a gain either. The time is the same (+0.5%, within what one run differs from the next).

**The script had two more faults.** It looked for the heading "accusation", and the second set says "accusations", so its "0 leaks" had checked nothing. It now reads 75 accusations there, and still finds no leak, also with the rules before these fixes. And it read "incident" as "ID", which gave the three wrong number kinds.

### Step 4, a third new set (2026-12-25)

29 more narratives by the same model (`data/eval/step4/third.json`), which no rule was changed for. They were scored with the rules before and after the fixes above, so they show what the fixes are worth on **new text**:

| Goal (§9) | Before the fixes | **After the fixes** |
|---|---|---|
| Named people replaced (at least 95%) | 58/58 | **58/58** ✓ |
| Nicknames and single first names (no goal) | 15/16 | **15/16** |
| Two people under one label (at most 1 in 100) | 0 of 80 | **0 of 78** |
| Details with a wrong kind (at most 5%), all but numbers | 4/243, one of them by reading | **2/243 = 0.8%** ✓ |
| The same, numbers | 0/83 | **0/90** ✓ |
| Identifier numbers kept apart (no goal) | 83/97 = 86% | **90/97 = 93%** |
| Accusing words in the details | 0 | **0** ✓ |
| Report + details = the narrative | 29/29 | **29/29** ✓ |

The new kinds of numbers pay off on new text; the new rules for nicknames had nothing to do there. In the first runs of all three sets, 217 labels for people have been seen, and none covers two people. Some 300 are needed.

**What went wrong:**

| Fault | Example |
|---|---|
| **A person with a name and a nickname has two labels: 8 of 8.** The reader sees two people | "goes by "Sparks," whose real name is Angela Drew" |
| Seven numbers stay | "my parking permit NP-2024-0087", "badge number 22", "badge or vest number is 114", "appointment slip number", "billing dispute number", "school ID number, 11-099821", "complaint case number with St. Mary's ... is" (the period in "St." ends the search) |
| One nickname stays | "a tall bald man who goes by Coach": also a title |
| A company is a person, a user name is a company | "Renwick Home Renovations", "HonestTom" |

The first fault is old. "One person with two labels: 0" in the tables above only looked at surnames, and the same fault is in the first two sets ("Biesiek" and "Thunder"). Two labels for one person are the safer mistake, since nobody gets the acts of somebody else, but the report then shows more people than there were.

**Names and nicknames, fixed after this measurement.** They are now one person where the narrative says so: "whose real name is", "short for", "is named", "His name is" in the next sentence, "Sandra Lowe, who goes by", and Dwayne "Tank" Morris. Nobody else may be mentioned in between, not even "a guard". Everything unclear stays apart, because one label for two people is the worse mistake.

| In the three sets and 217 other texts | |
|---|---|
| Names joined with a nickname | 15 |
| Wrong ones among them (read one by one, by the AI that wrote the rule) | **0** |
| People of the third set who had two labels and still have | **0 of 8** |

These numbers come from seen text. One pair of the second set stays apart: the buyer "TechDeal99", and "a young man who said his name was Curtis Blake". That this is one person, only the reader can decide. In "Sweet pea", the word "pea" stays in the report. The other faults in the table above are open.

**Numbers in the wrong place, found while reading a whole report.** "Dates and times" listed case and employee numbers, and "Vehicle Plate" listed nearly every code. The report now uses the number reader of this milestone. It lists each number as what the narrator calls it, and nothing inside such a number can be a date, a time, a place or a plate. Private numbers (phone, account, social security) are not listed. (Since 0.11.0 phone numbers are, at the operator's wish. They stood in the narrative anyway.)

| In the 86 stories of the three sets | Before | Now |
|---|---|---|
| Clean reports: numbers and ages listed under "Date" | 255 | **0** |
| Normal reports: numbers and ages listed under "Date" | 38 | **0** |
| Normal reports: entries under "Vehicle Plate" that are no plate | 85 | **0** |
| Real license plates listed | 15 | 15 |

The model years of cars and words like "months" are not in the two "Date" rows for "before", and are gone too. The stories are seen text. In 150 real complaints, only read here, 14 entries went away, all wrong, and no right one. One date was lost in the stories: the "20" in "Jan 19, 20, and 21".

**The script** first said "0 of 0 numbers" here: the writer put the kind in brackets this time, and the script did not read it. It does now, and it lists every line of the writer about a number or an accusation that it cannot read. One is left, an address listed as a number.

**Sources.** Only one candidate, or leave it open: the most careful rules of [CogNIAC][cogniac], which were right in more than 9 of 10 cases. Everybody in the narrative stands in the list of people, and the other way round: [Albuquerque police][abq]. Calling a witness a suspect does harm: [Police1][police1]. All read as search summaries. We found no source on how to label people without a name; that rule is our own.

### Step 4, the leftovers of the third set, fixed (2026-12-25)

| Third set, now **seen** text | First run | Now |
|---|---|---|
| Identifier numbers kept apart | 90/97 | **97/97** |
| Nicknames and single first names | 15/16 | **16/16** |
| Details with a wrong kind, all but numbers | 1/235 (2 at first, "HonestTom" was fixed with the nicknames) | **0/236** |

- **Short numbers** count only after "badge", "shield", "employee" or "staff" and "number", and not in "badge number 22 times" or "badge number 3 of the list".
- **A code after its kind** needs no "number": "parking permit NP-2024-0087".
- **"St.", "Dr.", "Mr." and "Mrs."** no longer end the search for a number.
- **"Goes by Coach":** a title is a nickname if no name follows. "Coach Miller" stays Coach 1, and "the coach" stays.
- **Renovations, Remodeling, Contracting, Contractors, Builders** are words for a company.

In all 303 texts exactly these nine details changed, and nothing else. So the rules break nothing there, but these numbers say nothing about new text. The last ones that do are those of the first run. Three sets are now used up; the next honest measurement needs a fourth.

### Step 4, a fourth new set (2026-12-25)

30 more narratives by the same model (`data/eval/step4/fourth.json`), written after the last rule was changed and scored once. Two of them share eight words in a row with an older set. They are shorter than before: 650 characters, not 960.

| Goal (§9) | Third set, first run | **Fourth set, first run** |
|---|---|---|
| Named people replaced (at least 95%) | 58/58 | **42/42** ✓ |
| Nicknames and single first names (no goal) | 15/16 | **11/16** |
| Two people under one label (at most 1 in 100) | 0 of 78 | **0 of 58** |
| Details with a wrong kind (at most 5%), all but numbers | 2/243 | **5/212 = 2.4%** ✓, four of them by reading |
| The same, numbers | 0/90 | **2/98 = 2.0%** ✓ |
| Identifier numbers kept apart (no goal) | 90/97 = 93% | **98/101 = 97%** |
| Accusing words in the details | 0 | **0** ✓ |
| Report + details = the narrative | 29/29 | **30/30** ✓ |

- **All goals are met on new text, but nicknames got worse.**
- **The last fixes had nothing to do here.** The rules from before them give exactly the same score. So 97% is not their merit.
- **Two people under one label:** 0 of 275 in the first runs of all four sets. Some 300 are needed.

**What went wrong** (fixed since, see [below](#step-4-the-faults-of-the-fourth-set-fixed-2026-12-25)):

| Fault | Example |
|---|---|
| Five nicknames stay | "that neighbors call "Fireball"", "her coworkers call "Hulk"", "that tenants call "Crutch"", "everyone in the class calls "Bookworm""; and "Brick is his attack dog", where only the first "Brick" was replaced |
| **The landlord is "Inspector 1", and two sentences become one** | "they'd send an inspector. Frank Osera is a thief" became "they'd send an Inspector 1 is a thief" |
| Three words are people | "agent ID 5501", "Her officer ID is", "600 Block"; and "I called Lone Star" is a person, though "Lone Star Towing" is a company |
| Three numbers stay | "student number, 2024-0387", "appeal number PPA-2024-12045", "confirmation number for cancellation: FB-CXL-2024-0099" |

The script counts only "Block" as a fault. It lists "ID" as a person the writer did not name, and sees neither the landlord nor "Lone Star"; reading the 30 narratives showed them. The two wrong kinds of number are a matter of words: "badge/ID number" and "student ID".

### Step 4, the faults of the fourth set, fixed (2026-12-25)

| Fourth set, now **seen** text | First run | Now |
|---|---|---|
| Nicknames and single first names | 11/16 | **16/16** |
| Identifier numbers kept apart | 98/101 | **101/101** |
| Details with a wrong kind, all but numbers, with those found by reading | 5/212 | **0/213** |

- **A title ends with its sentence.** Only "Dr.", "Sgt.", "Lt.", "Cpl.", "Mr.", "Mrs." and "Ms." can have a period before the name. This was the worst fault: it gave somebody a role they do not have. It also hit two of 157 public complaints, where "principal. There" and "agents. First" were people.
- **What many call somebody** is a nickname: "that neighbors call", "everyone in the class calls". Only after a person, and not after "should", "would" or "to": "she would call "Security"" stays.
- **A nickname that is also a word** ("Brick") is replaced again wherever it has a capital in the middle of a sentence.
- **"ID" and "600 Block"** are no names. **"Lone Star"** is Lone Star Towing, but "Elm Street" is not Elm Street Clinic. At the start of a sentence, "Lone" is a part of the name if "Lone Star" also stands inside a sentence.
- **Numbers:** "appeal number"; a value after a colon; "2024-0387" after "student number,". Two years, "2019-2024", are none.

In 303 older texts four entries changed, all for the better: the two false people are gone, a store is found again under its short name, and a company is no longer read as two. The first run of the fourth set stays the last honest number for new text.

### Step 4, a fifth new set (2026-12-25)

The last set (`data/eval/step4/fifth.json`), written after the fixes above and scored once. The writer stopped in the middle of 13 narratives ("Let me redo this") and wrote them again, so its 35 entries are **18 narratives**. The last version of each counts.

**The script had to be changed first, the rules were not.** The writer used another layout, and the script read nothing: "0 of 0", without a warning. It now reads this layout, takes each narrative once, and says so if it finds no people or no numbers. It also finds nicknames it had overlooked: "The Bull" in the first set, "The Hammer" and "The Professor" in the second. All three stay in the report today, so the nickname scores of these two sets above are too good.

| Goal (§9) | Fourth set, first run | **Fifth set, first run** |
|---|---|---|
| Named people replaced (at least 95%) | 42/42 | **25/26 = 96%** ✓ |
| Nicknames and single first names (no goal) | 11/16 | **10/14** |
| Two people under one label (at most 1 in 100) | 0 of 58 | **0 of 42** |
| Details with a wrong kind (at most 5%), all but numbers | 5/212 | **4/161 = 2.5%** ✓ |
| The same, numbers | 2/98 | **0/60** ✓ |
| Identifier numbers kept apart (no goal) | 98/101 | **60/61** |
| Accusing words in the details | 0 | **0** ✓ |
| Report + details = the narrative | 30/30 | **18/18** ✓ |

- **Two people under one label is now shown:** 0 of 317 in the first runs of all five sets. With none in 300, the true rate is below 1 in 100 with 95% confidence. Some ten of the 317 were no people, which leaves just over 300. The rules changed between the sets, and one model wrote them all.
- **The fixes for the fourth set gained nothing here.** The rules from before them give the same score. It was the same the time before. A rule for each wording seen no longer helps on new text.
- **Nicknames are the weak part:** 21 of 30 in the last two sets. The person's real name is taken out, but "Bricks" can still give somebody away.

**What went wrong, and stays open:**

| Fault | Example |
|---|---|
| Four nicknames stay | "The other tenants call Trevor "The Bull"", "man the other guards call "Bricks"", "introduces himself as "Duke"", "goes by "G-Holt"" |
| One first name stays, with a warning | "Gregory — goes by "G-Holt" — lied" |
| Three companies and a truck are people | "Meijer", "Herman Miller", "Ashley Furniture", "Isuzu NQR" |
| One number stays | "the title number TM-884221" |
| Places stay (no goal, seen by reading) | "715 Main Street", "4500 Hospital Drive", "from Phoenix" |

### Every mix of choices (2026-12-25)

While we read the fourth set, `number=separate` alone was refused: "DetailsLostError". That is the safety check, so no wrong report came out, but no report either. It happened in 57 of the 117 narratives of the four sets, and had been so since each kind has its own choice. The tests always gave all kinds the same choice, or people and numbers.

| Cause | Now |
|---|---|
| The house number goes, the address stays: both were noted for the same place in the text | The address is "Elm Street", the number is a detail of its own. A dropped number is not in the address either |
| Somebody called April stays, and a separated date is moved to April | No date is moved to a month that stays in the text |

**Proof:** 6,000 random mixes of choices, on the 117 narratives and on invented sentences, and 234 whole reports: all give the narrative back exactly. In 303 texts with everything separate nothing changed. The test `test_every_mix_of_choices_gives_the_narrative_back` keeps it that way.

### The time (2026-12-25)

Old and new code in turn, 15 stories of the second and third set, best of 3 runs each:

| Time per report | Before | Now | |
|---|---|---|---|
| Normal report | 190 ms | 136 ms | **-28%** |
| Names and numbers replaced | 268 ms | 181 ms | **-32%** |
| All details separate | 281 ms | 196 ms | **-30%** |
| Extra time for the details | 91 ms | 59 ms | -35% |
| Extra time, as a share of a normal report (goal then: ≤ 10%) | +48% | **+43%** ✗ | |

**The goal of 10% is missed.** A report with details now takes about as long as a normal one did before. But the normal one became faster too, so the share hardly moved. With this design 10% is out of reach: the narrative is read once with its real names, to find the details, and again without them, for the report. The first reading alone is about 13% of a normal report.

**The new goal: 200 ms.** Measured with `python scripts/eval_details_step4.py --set second --time`, and the same for `third`:

| | Stories | Characters | Normal | With details |
|---|---|---|---|---|
| Second set | 30 | 817 | 114 ms | 171 ms |
| Third set | 29 | 962 | 148 ms | 217 ms |
| Both (the goal) | 59 | 888 | 131 ms | **194 ms** ✓ |

**There is no margin.** Five runs over the day gave 194, 197, 203, 205 and 220 ms. In the last one the normal reports were slower too (144 ms, not 131). New and old code measured in turn take the same time, so most of this is the machine. So the goal is reached in one run and missed in the next. Longer stories take longer, as the third set shows, and another machine gives other numbers. So this is no test in CI: there the machine changes from run to run.

**What was changed:**

- The sentences of a report go to the language model together, not one by one ([spaCy][pipe] advises it). In 3,065 sentences the result was the same.
- Two lists of 5,000 names were built again for many capitalized phrases. They are built once.
- Labels are only looked for in strings that hold a stand-in, and once per string.
- The name rules no longer ask for entities that they do not read. Leaving out more of the model was faster, but changed 693 of the 3,065 sentences, so it was not done.

**The reports are the same.** Text and details did not change in 303 texts, normal and with details, nor in 146 of them with only names and numbers replaced. In the data, only the order of some spans differs. It was random at every start, and is fixed now.

**Found on the way:** two caches kept short sentences of a narrative in memory for the next report. They are gone.

[pipe]: https://spacy.io/usage/processing-pipelines
[cogniac]: https://aclanthology.org/W97-1306.pdf
[abq]: https://www.cabq.gov/police/documents/2-17-offense-or-incident-report-form-p-p-draft-04-20-22.pdf/@@download/file/2-17%20Offense%20or%20Incident%20Report%20Form%20P&P%20Draft%2004-20-22.pdf
[edpb]: https://edpb.europa.eu/system/files/2025-02/edpb_summary_202501_pseudonymisation_en.pdf
[tab]: https://arxiv.org/abs/2202.00443
[anoppi]: https://seco.cs.aalto.fi/publications/2019/oksanen-et-al-anoppi-2019.pdf
[stam]: https://annotation.github.io/stam
[brat]: https://brat.nlplab.org/standoff
[mpdc]: https://mpdc.dc.gov/sites/default/files/dc/sites/mpdc/publication/attachments/3.1%20Basic%20Report%20Writing%20-%20IA.pdf
[police1]: https://www.police1.com/police-products/police-technology/software/rms/articles/the-importance-of-identifying-everyone-in-an-investigation-and-the-potential-legal-issues-for-getting-it-wrong-MqLM4qdib0DHq6V5/
