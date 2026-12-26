# Changelog

What changed for people and programs that use NTNRT. The layout follows [Keep a Changelog](https://keepachangelog.com/).

Two numbers matter:

- **The version** below, of the whole package. Under 1.0 anything may change, because the reports are pre-alpha.
- **The result format** (`format_version` in the JSON). Within 1.x, saved results stay readable: see [`factualreport/result.py`](factualreport/result.py).

## [Unreleased]

## [0.15.0] - 2026-12-26

**The server makes several times as many reports.** The reports themselves are the same, word for word. On 4 cores, the way it is installed now makes about 690 reports of ordinary length a minute; before, more workers made it slower ([the numbers](docs/PERFORMANCE.md)).

**After an update, look at `workers` in `/etc/factualreport/config.toml`.** The installer never changes your settings. The best number is your cores less one.

### Added

- **`install_platform.sh --python 3.14`** gives the program a Python of its own, fetched with uv. It is about half as fast again as 3.11. `--python 3.14t` takes the free-threaded one: half the memory, but a longer installation.
- **`[queue].pool`:** `"processes"`, `"threads"` or `"auto"`, which takes what suits the Python.
- `scripts/bench_workers.py` measures your own computer.
- Python 3.14 is tested with every change, and so is the installation on a server.

### Changed

- **Each worker is a process of its own.** They were threads, and Python lets only one thread compute at a time. On a free-threaded Python they are still threads, each with its own language model.
- **The installer makes the new version beside the running one** and changes over at the end. If something fails, nothing has changed, and the version before stays on the disk. In new settings it writes a number of workers that suits the computer, not 2.
- A worker loads its language model at the start, so the first report does not wait for it.

### Fixed

- **A worker that crashes no longer takes the daemon with it.** A new one takes its place.
- **A text that crashes its worker again and again** is given up after three times. It went back to the queue forever.
- The event log was opened and closed for each of the more than 30 entries of a report. That took about a quarter of the time.

## [0.14.0] - 2026-12-26

**Still pre-alpha: a person must compare every report with the original narrative.** Listed events keep more of what the narrator said about them. The result format is the same, but the lines of events are longer: a program that compares them word for word will see differences.

In our 177 test narratives, the events had lost 592 details. Now it is 344. Of 949 event lines, 207 are more complete.

### Changed

- **An event keeps when, where, with what, for what and without what it happened,** as written: "Officer Priya Nair stopped Reporter for a broken tail light on March 14th, 2025", "Kevin Marsh borrowed Reporter's car without asking on May 3rd, 2025", "Reporter was admitted to Lakeside Hospital on October 2nd, 2025 with chest pain".
- **It keeps the name that is given:** "Reporter spoke with a rep named Darryl Jones", not "with a rep".
- **A detail stays out if keeping it would need a guess:** a time that depends on another event ("the next morning"), a judgment ("for no reason"), an accusation, a quotation, an unclear "his", or words that would have to be cut ("for a violation I did not commit"). A date belongs only to the act it stands with.
- An act told once with a date and once without gives two lines. NTNRT cannot know that it is the same one.

### Fixed

- **"Mike's Pizza" became "Mike Petrosky's Pizza"** if a Mike Petrosky was in the story.

## [0.13.0] - 2026-12-26

**Still pre-alpha: a person must compare every report with the original narrative.** The list SENTENCES WITHOUT A LISTED EVENT is shorter and more honest. The result format is the same.

In our 177 test narratives, 907 sentences stood in that list. 189 of them now have a better place. But 87 others are new in it, because the reports had hidden something. So it has 805 now.

### Fixed

- **An act was missing without a word if another act of its sentence was listed.** "I messaged him and he called me names" gave only the message. The sentence is now listed with the reason "one act of it is listed, but it tells more".
- **Sentences whose acts were all listed stood in the list all the same,** when they had a date with a year or a badge number.
- **What a person said is a claim, also without an act in it:** "Officer Nguyen said my headlight was out" stands under REPORTED CLAIMS.

### Changed

- **"She told me to sign a warning" and "I asked him to stop" are listed as events,** like "he ordered me to leave" before. A request in quotation marks, or one that may be a judgment ("told me to be honest"), is not.
- **"I ordered a cake" is an event.**
- **"I want a refund" stands under SAID WITH A RESERVATION,** as a wish.
- **"My case number is AB-12" is not repeated in the list,** if REFERENCE DATA gives the same number for the same sentence.
- The list now says that a listed act can lack a detail, such as its reason ("stopped me for a broken tail light").

## [0.12.0] - 2026-12-26

**Still pre-alpha: a person must compare every report with the original narrative.** The sections of a report are cleaner. The result format is the same.

### Fixed

- **A sentence stood in full under two, three or four headings.** It now stands in full under one. In our 177 test narratives, 71 reports repeated 90 whole sentences; now none does. A quotation, or a clause that has a section of its own, can still stand beside its sentence.
  - What somebody told Reporter stands under REPORTED CLAIMS, also if Reporter denies something in the same sentence. All other denials stand under DENIALS only.
  - A complaint with a case number stands under ADMINISTRATIVE ACTIONS only.
  - A later act that FOLLOW-UP ACTIONS or ADMINISTRATIVE ACTIONS tells with more detail is no longer listed under OBSERVED EVENTS too.
- **Sentences whose main act was missing.** "He hammered on my door because he said I owe more" counted as shown if only its last clause was. It is now listed under SENTENCES WITHOUT A LISTED EVENT.
- **Broken things were injuries.** "He said I had a broken taillight" and "he needed to cut the budget" stood under SELF-REPORTED STATE (INJURY). A cut or a break now counts only of a part of the body.
- **ITEMS DISCOVERED listed scraps** such as "it" and "arm". It now needs a search in the story.
- **"Dr. Hall lied, and the case worker confirmed it" was a medical finding.** Now the doctor or nurse must be the one who examined, diagnosed or confirmed.
- **REPORTED CLAIMS held sentences that nobody told Reporter,** such as "I want this reported" and "He asked me what I saw".

### Changed

- **A wish or a question is shown whole** under SAID WITH A RESERVATION: "I want his account banned" instead of "his account banned".
- A section with nothing left to show is left out.

## [0.11.1] - 2026-12-26

**Still pre-alpha: a person must compare every report with the original narrative.** Reports are the same as in 0.11.0. This version makes the platform's time estimates right.

### Fixed

- **Platform: the time a report still needs was shown as almost nothing,** because the steps still to come were counted as zero. It now follows from the length of the text and the pace of the last ten reports, and is corrected by how fast the report goes so far.
- **Platform: the time in the queue** counts the reports that are running, the length of the reports ahead, and the number of workers. Before, it was the average time of a report times the place in the queue.

### Changed

- **Platform: the daemon keeps the number of characters of each text with its job.** After an update it gives no estimate until one report was made.

## [0.11.0] - 2026-12-26

**Still pre-alpha: a person must compare every report with the original narrative.**

### Added

- **Phone numbers stand under REFERENCE DATA:** `Phone number: 614-555-0289`, or `[Phone 1]` if numbers are replaced. The same number in two ways of writing is listed once. They were left out as private, but the narrative in the same report always had them. Account and social security numbers are still not listed.

### Fixed

- **Some phone numbers were not replaced by labels:** ten digits in a row (`6145550289`), seven digits (`555-0142`), `614/555-0289` and `1-800-FLOWERS`. The first two count as phone numbers only if the sentence says so, as in "he texted me from" or "I called the desk at".
- **An extension belongs to its phone number.** "614-555-0289 ext. 204" is now one label instead of two.
- "[Phone 1] and Dr" was listed as a place.

## [0.10.1] - 2026-12-26

**Still pre-alpha: a person must compare every report with the original narrative.** Reports are the same as in 0.10.0. This version makes the platform fit for a server.

### Added

- **Platform: `scripts/install_platform.sh` installs `fr web` too,** as the service `fr-web`, and writes a token for the API into new settings. Run it again to update. Your settings and your changes to the services stay.

### Changed

- **Platform: the services run as the user `factualreport`,** no longer as root. They can write only their own folder, nobody else can read it, and they cannot reach other computers. If an AI model or a telemetry collector elsewhere is in use, that has to be allowed: see the README.
- **Platform: `fr web` runs on waitress** instead of Flask's development server, and writes no line for each request any more. Each line held the number of a job. It needs the package `waitress`, which comes with `ntnrt[web]`.

### Fixed

- **Platform: the service `fr-platform` never started.** Its file called `fr serve --config`, but `fr` wants `--config` first. If you installed it from an earlier version, remove `/etc/systemd/system/fr-platform.service`: it would win over the new one.

## [0.10.0] - 2026-12-26

**Still pre-alpha: a person must compare every report with the original narrative.** Printed reports are the same as in 0.9.0. The JSON has two new fields, and long texts with labels now get their report.

### Added

- **Every line says which sentences it comes from.** In the JSON, `said_in` of an item holds the numbers of the sentences, and the new `sentences` holds all sentences in order. A date or a person can come from several. Only the Reporter and the narrative as a whole have no source. The result format is now **1.6**; the printed report did not change.

### Fixed

- **Long texts with labels often ended without a report** (`CLEAN_REPORT_FAILED`), from about ten different cities or organizations on. No name got out: the Engine noticed that the labels and the names file would not give the narrative back, and stopped. The invented names it works with were extended after the tenth ("Denver", then "Denverton"), and the first was also found inside the second.

### Changed

- **Long texts take less time,** most of all with labels: 20,000 characters take about 9 seconds instead of 34. Several steps read the whole text again for every name, act and badge number.

## [0.9.0] - 2026-12-26

**Still pre-alpha: a person must compare every report with the original narrative.** Reports are the same as in 0.8.0.

### Added

- **Platform: delete what a job holds.** `DELETE /api/v1/jobs/<id>` and `fr delete <job-id>` delete the narrative, the report and the list of names at once. A job that has not ended is cancelled. The job's log stays, and says when that was. `/api/v1` is now at version 1.2: see [`api-1.2.json`](factualexec/schema/api-1.2.json).
- **Platform: automatic deletion,** if you want it. With `[store].delete_automatically = true`, `fr serve` deletes what is older than `report_retention_days`, every hour. It is off by default, so an update deletes nothing. `/api/v1/health` says after how many days.

### Changed

- **`fr gc` and every deletion also remove the message of an error** from the database, because it can hold words of the narrative. The kind of error stays.

### Fixed

- **Telemetry sent the message of an error to the collector.** Now it sends only the kind of error.
- **A cancelled job could run all the same** if it was cancelled at the very moment a worker took it.
- **One file that cannot be deleted** no longer ends `fr gc` before the others.

## [0.8.0] - 2026-12-25

**Still pre-alpha: a person must compare every report with the original narrative.**

### Check before you update

- **Some entries stand in other sections of the report and of the JSON.** "I filed a complaint" moved from `legal_allegations` to `administrative_actions`. What the narrator told somebody moved from `reported_claims` to `reservations`, if no other section shows it. See "Fixed".

### Added

- **Every changed word.** `changes` in the JSON lists each place where the neutral narrative has other words than the narrator: the words before and after, and the sentence. It is found by comparing the two texts, so a rule cannot change a word unnoticed. Before, only some of the changes were in the JSON, under `original_wording`. The result format is now 1.5; the printed report has no such list.

### Fixed

- **With labels, companies like "Riverside Furniture Co." kept their real name.** Now "Co.", "& Co.", "Bros.", "LLP" and "PLLC" mark a company too. "Riverside Furniture Company" and "Riverside Furniture" get the same label.
- **"I called Acme Inc. He hung up."** keeps its period when the name becomes a label.
- **No organization or place among the people.** "Franklin Public Library" was listed as a person if spaCy took it for one. Nobody is listed twice any more because of "Ruth Steinman's".
- **With labels, "Dunphy" is Robert Dunphy**, and not his "Dunphy Properties". Before, sentences about the man had the label of the company. "SoleQuest" and "SoleQuest Inc." have one label.
- **Reported claims are only what others told.** "I asked Tull what was happening" and "emails proving I reported the heat" stood there too. An event told before "it clearly said March 5th" is listed again.
- **"I can be reached at 614-555-0289" is no reservation**, and "not just arrogant but negligent" is no denial.
- **Legal allegations and source-derived information** no longer repeat a clause next to its whole sentence.
- **A nickname is no quote.** A driver "who goes by "Spike,"" said nothing. A quote is no longer said to be from "day" or "tag".
- "SoleQuest Inc. Is": the abbreviation ends no sentence.

## [0.7.0] - 2026-12-25

**Still pre-alpha: a person must compare every report with the original narrative.**

### Added

- **Where an event comes from.** In the JSON, the items of `observed_events` and `unclear_events` have the narrator's `sentence` when the line is worded otherwise. The result format is now 1.4; the printed report is the same.
- **Platform: `/api/v1` is at version 1.1,** with two new routes. `/jobs/<id>/events` tells what happened to a job, without error texts or file paths. `/jobs/<id>/text` gives the narrative back as it was submitted, names included. See [`api-1.1.json`](factualexec/schema/api-1.1.json).

### Fixed

- **Platform, on Windows:** the daemon saved a narrative with its line breaks changed, so the file did not fit the fingerprint in the store. Reports were not affected.

## [0.6.0] - 2026-12-25

**Still pre-alpha: a person must compare every report with the original narrative.**

### Check before you update

- **Platform: with `auth.enabled`, reading jobs needs the token too.** `GET /api/jobs`, `/api/jobs/<id>` and its stream answered anybody before. Only the page and `/api/health` stay open. On the page, sign in to see the jobs.

### Added

- **Platform: an API for other programs, `/api/v1`.** Submit a narrative, follow it, and get the report and the names that were kept apart. It is described in [`api-1.0.json`](factualexec/schema/api-1.0.json) (OpenAPI).
- **Platform: names can be kept apart.** With `details="separate"` the daemon saves who the labels stand for in a file of its own, `<job>.details.json`. Before, they were lost. `fr gc` deletes it with the report.
- **Platform: how long it takes.** `fr status`, `fr watch` and the web page show the place in the queue and the estimated time.

### Changed

- **The local AI reviewer is another one by default:** the server at `http://127.0.0.1:8082/v1`, model `gpu-logic`. The platform's `[llm]` settings now apply to every job that does not say otherwise.

- **Every sentence has a place.** SENTENCES WITHOUT A LISTED EVENT now also has the sentences that no other section shows, about 2 more per report. In the data they are in `excerpts` and `unresolved_events`, with three new codes: `not_listed`, `no_event` and `no_verb`. The note "The list is not complete" is replaced by what can still be missing: one act of a sentence that tells several.

### Fixed

- **Platform: a saved report said where the narrative lies on the computer,** in its `metadata`.
- **Platform: other users of the computer could read narratives and reports.** New files are for the user of the daemon only. Files from before keep their permissions: `chmod 600 ~/.local/share/fr/reports/*`.
- **Platform:** the daemon no longer stops when Redis restarts.
- **Platform: a report that took longer than 30 seconds was made twice,** and other jobs waited meanwhile.
- **Platform:** a job is `failed`, not `refused`, when the Engine could not make the report. `refused` now always means that the text was not suitable.

## [0.5.0] - 2026-12-25

**Still pre-alpha: a person must compare every report with the original narrative.** In real texts about 1 accusation in 4 gets no warning, and about 1 act in 3 is missing from the events. What is new: names, places and other details can be kept apart from the report, one person has one label, and PLEASE CHECK finds more.

### Check before you update

- **Texts and labels in reports changed**, so programs that compare them must be adapted: labels of people, "[Badge 1]" instead of "[removed]", timeline wording, the section titles of sentences without an event. Saved results of 0.4.0 stay readable.
- **The package brings a second program and `redis` as a new dependency:** see *Platform* below. NTNRT and the Engine neither start nor need it.

### Added

- **The names can be kept apart instead of lost.** `Options(details="separate")` gives a report with labels and, in `report.details`, who and what the labels stand for. Both together give the narrative back exactly; the report alone never contains a name that was found. On the command line: `--details-file`. The file has its own format, 1.0, with a JSON Schema.
- **Not only names:** organizations, places, dates and times, vehicles and descriptions of people can be separated or dropped too, each kind by its own choice: `Options(details={"person": "separate", "date": "drop"})`, `--details person=separate,date=drop`. One word covers people, numbers, organizations and places.
- **The web page offers the same choices** and saves the details as a file. "Strip names" is now "Names and places".
- **People without a name are listed:** "the partner (not named; Officer Daniel Marsh's partner)". They replace "Individual (Unidentified)". In the data, such an entity has `of`.
- **The details say whose badge it is:** `"of": "Officer 1"`.
- **PLEASE CHECK finds accusations without an accusing word,** such as "I did not authorize this". A table of word weights points them out, and each such entry names the words that counted (in the JSON: `because`). On new complaints, 24% of the accusations get no sign, instead of 39%. The list gets about twice as long, about 0.8 entries per report, and nearly half of them accuse nobody. No sentence of the narrative changes.
- **Platform, a first preview:** the command `fr` puts narratives in a queue, works through them in the background and shows how far they are, in the terminal or on a local web page. It needs a running Redis server, and its web page the extra `web`. Settings and commands can still change. **Good to know before real narratives go in:** it keeps each narrative and report as an unencrypted file under `~/.local/share/fr`. `fr gc` deletes both once the job ended 30 days ago; it does not run by itself. The web page asks for no password. With `fr config set auth.token …` and `fr config set auth.enabled true` it wants a token before it takes a narrative, but anybody who can reach the page can still read the list of jobs. `fr tui` does not work on Windows.

### Changed

- **Reports take about a quarter less time**, and reports with separated or replaced details about 30% less. Every report and all details stay the same.
- **No piece of a narrative stays in memory after its report.** Two caches kept short sentences for the next one.
- The same narrative always gives the spans in the data in the same order.
- **One person has one label, in every section:** "Officer Daniel Marsh", also where the narrator says "Marsh". The list of people no longer adds "(Officer)". Programs that compare names will see other words.
- **The report and its data agree on who acted.** The data no longer names the nearest person for a "he" that the report leaves open; it lists the people it could mean.
- **No blame in a label:** "the suspect" and "the attacker" are "the individual" in events. The role `subject_officer` is now `officer`.
- **Numbers in a clean report have labels:** "badge [Badge 1]" instead of "badge [removed]". The same number always gets the same label. Programs that look for `[removed]` must change.
- `Options(clean_report=True)` is now short for `details="person=drop,number=drop"`. The options in the record have the new entry `details`.
- Excerpts end with a whole word, in all reports.
- **No section repeats an accusation as the report's own.** The timeline uses the neutral wording, and the reporter's exact words stand in quotation marks. Programs that compare the text of timeline items will see other words.
- **"Allegedly" is explained** at the top of every report that uses it.
- "Started harassing me" is no longer an observed event, and "a harassing letter" is listed as "an allegedly harassing letter".
- **PLEASE CHECK misses fewer accusing words.** It now also lists those said in passing ("I filed evidence of fraud with the police"), opinions ("I feel this is unfair", as *Reporter's opinion*) and misspelled ones. A repeated word is printed once, with a count; the data has every use. On new text these words alone helped little: 40% of the accusations got no warning instead of 44% ([measured by two AI judges](https://github.com/cyberpunk042/Narrative-to-Neutral-Report-Transformer/blob/main/docs/milestones/two_judges.md)). The table above helps more.
- **One list instead of two.** SENTENCES WITHOUT A LISTED EVENT replaces NARRATIVE EXCERPTS and EVENTS (ACTOR UNRESOLVED), which held the same sentences. It prints each one in full, with a plain reason instead of a code. In the data both sections stay; the `note` of `excerpts` is now the plain reason, and the `title` of both is new.
- **Faster:** a report takes 6 to 8% less time than before the Engine.
- **Result format 1.3:** a timeline item has `sentence`, the original, if its wording was changed.

### Fixed

- **An act could disappear** in sentences such as "Officer Marsh, badge #4471, grabbed my arm".
- **A badge is no longer "officer unknown"** when the narrative says whose it is. "Shield no. 2231" and "Officer Marsh (#4471)" are recognized.
- **A clean report calls fewer companies and cities "Person 1":** "HomeNest", "Newark Board of Education" and the city in an address are recognized.
- **A clean report kept a surname** in "Moss and Kowalski are liars", without a warning, though "Angela Moss" was replaced elsewhere.
- **A clean report could lose a person in the name of a company:** "Daniel Marsh of Brightwell Security came" became "Company 1 came".
- **A clean report finds more nicknames and numbers:** "her name tag said "Dolly"", "lease number", "patient chart number", "badge number of 5512".
- **Every mix of choices works.** `--details number=separate` alone was refused with an error if the narrative had an address. So was a separated date if it was moved to April and somebody called April stayed in the report.
- **A title ends with its sentence.** "They sent an inspector. Frank Osera lied" made Frank Osera an inspector in a clean report, and one sentence of two.
- **More nicknames are found:** "a woman with glasses everyone in the class calls "Bookworm"". "ID" and "600 Block" are no longer people.
- **More identifiers are found:** "badge number 22", "parking permit NP-2024-0087", "appointment slip number is", "case number with St. Mary's is", and a man "who goes by Coach".
- **Numbers are listed as what the narrator calls them:** "Case number: RIAG-2024-1220", "Employee Id: PR-2204". They stood under "Date" and "Vehicle Plate". In the data, such an identifier has the type `other` and the narrator's word in `label`. No speeds, ZIP codes, ages, model years or "months" as dates any more.
- **A name and its nickname are one person** in a clean report, if the narrative says so: "goes by "Sparks," whose real name is Angela Drew".
- Mr. Webb and Mrs. Webb are two people, and "the baker" is not Officer Baker.
- **A clean report kept a surname that is also an ordinary word:** after "Officer Daniel Marsh", the name stayed in "Marsh is rude", without a warning. "Officer Black", "Officer White" and "Officer Daniel Park" stayed as well.
- **A clean report of scanned pages often failed** with no result, for example when a letter was glued to a name. It also could show a piece of an invented name ("Doctor 4 La...").
- **A clean report lost the word in front of a title:** "At 9:15 PM Officer Marsh" became "At 9:15 Officer 1", and "At Walmart Officer Marsh" became "At Officer 1".
- A clean report no longer calls a company or a diner "Person 1".
- **Wrong kinds:** a case number is no longer listed as a date, and "at 118 Elm", "red 2019" and "at 937-" no longer as vehicle plates.
- The last clean-up of the page no longer edits the reporter's exact words.

## [0.4.0] - 2026-12-24

The first release. **Pre-alpha: a person must compare every report with the original narrative.** In our tests about 1 act in 3 is missing from the events, and about 1 accusation in 4 passes as fact.

### Added

- **`factualreport`, the Engine for other programs:** `Engine().run(text, Options(…))` gives a report, its data and a record of how it was made.
- **A stable result format** with a JSON Schema, now 1.2: `report.to_json()` or `--format result`.
- **Input checks.** Another language, an empty text or more than 100,000 characters is refused, with the reason. A single foreign sentence is listed as not analyzed.
- **`certainty`.** Each item can say how the narrator put it ("maybe", "I think", "she said"), and the report has the section SAID WITH A RESERVATION.
- **Rules of your own** for another field, checked when they are loaded: `load_adapter("housing.yaml")`.
- **Clean report:** replaces the names and numbers it finds.
- **AI review**, off unless asked for.

### Changed

- **One command installs everything**, the English language model included.
- **`Engine()` fails at once** if the language model is missing. Before, every report came back as an `error`.
- **Silent when used from another program.** Set `NTNRT_LOG_LEVEL=info`, or call `ntnrt.core.logging.configure_logging("info")`, to get the log back.
- The Engine has no version number of its own any more. `versions.engine` in a record is the package version.

### Known limits

- English only. The language check lets about 2 in 100 foreign texts pass, nearly always with a warning.
- The clean report misses some names.
- No real AI model has been tested with the review; only its checks have.
