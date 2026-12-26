# NTNRT — Narrative-to-Neutral Report Transformer

> A local, deterministic pipeline that converts first‑person narratives into neutral, fact‑focused, legally cautious text — preserving lived experience while stripping accusation, intent, and inflammatory phrasing.

[![CI](https://github.com/cyberpunk042/Narrative-to-Neutral-Report-Transformer/actions/workflows/ci.yml/badge.svg)](https://github.com/cyberpunk042/Narrative-to-Neutral-Report-Transformer/actions/workflows/ci.yml)
[![License: Apache-2.0](https://img.shields.io/badge/License-Apache--2.0-blue.svg)](LICENSE.md)
[![Python ≥ 3.11](https://img.shields.io/badge/python-%E2%89%A53.11-blue.svg)](pyproject.toml)

---

## What it is

NTNRT is a **local text‑to‑text transformer** that runs a deterministic, inspectable pipeline over a raw narrative and emits a constrained output that:

- Keeps the narrator's own account in the first person, and lists events separately in the third person ("Reporter").
- Foregrounds observable actions and direct statements.
- Removes legal conclusions, intent attribution, and charged terminology.
- Exposes structure (atomic statements, entities, events, identifiers, timeline) when requested.

It is a tool for **language hygiene**, not truth determination.

## What it is NOT

NTNRT is not a reporting platform, a complaint submission system, a verification engine, a legal judgment tool, or an incident database. It does not determine whether events occurred, assign fault, or replace courts, journalism, or oversight bodies. See [`docs/SCOPE_AND_ETHICS.md`](docs/SCOPE_AND_ETHICS.md) for the full ethical framing.

---

## Status

**Version:** `0.15.0` ([changes](CHANGELOG.md)) · **Maturity:** Pre-Alpha (PyPI classifier *Development Status :: 2 - Pre-Alpha*)

NTNRT currently ships:

- A multi-pipeline CLI (`default`, `raw`, `structured_only`).
- A default pipeline of 30 passes spanning normalization, segmentation, decomposition, classification, entity/event extraction, coreference, timeline, policy, selection, and rendering.
- A typed Intermediate Representation (**IR v0.1.0** — see [`docs/IR_SPEC_v0_1.md`](docs/IR_SPEC_v0_1.md)).
- Three policy profiles (`base`, `standard`, `law_enforcement`).
- Five selection modes (`strict`, `full`, `timeline`, `events`, `recompose`).
- Five output formats (`text`, `result`, `json`, `ir`, `structured`).
- A Flask web UI that exercises the same pipelines.

Roadmap to first alpha is tracked in [`docs/milestones/road_to_pre_alpha.md`](docs/milestones/road_to_pre_alpha.md).

**This is not intended for production use.** A person must compare every report with the original narrative. Many accusations still pass through unchanged: on new texts, about 1 in 4 get neither "allegedly" nor a "please check" note ([measured by two AI judges](docs/milestones/accusation_milestone.md#result-the-goals-are-reached)). Names and badge numbers are printed unless you ask for a [clean report](#clean-report).

[`docs/STATE_OF_NTNRT.md`](docs/STATE_OF_NTNRT.md) lists what works, what was broken and what is still wrong.

---

## Install

NTNRT requires **Python ≥ 3.11**. One command installs it, the English language model included:

```bash
pip install https://github.com/cyberpunk042/Narrative-to-Neutral-Report-Transformer/releases/download/v0.15.0/ntnrt-0.15.0-py3-none-any.whl
```

It is not on PyPI, which accepts no package that brings its language model along.

### To work on NTNRT

```bash
git clone https://github.com/cyberpunk042/Narrative-to-Neutral-Report-Transformer.git
cd Narrative-to-Neutral-Report-Transformer
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
```

On **Windows** (PowerShell), the same steps are:

```powershell
git clone https://github.com/cyberpunk042/Narrative-to-Neutral-Report-Transformer.git
cd Narrative-to-Neutral-Report-Transformer
py -m venv .venv
.venv\Scripts\python -m pip install -e ".[dev]"
```

There, write `.venv\Scripts\python` wherever this page says `python`. This way the environment needs no activation, which PowerShell may block.

### Optional extras

The package declares optional dependency groups in [`pyproject.toml`](pyproject.toml):

| Extra        | Installs                                           | When you need it                                              |
| ------------ | -------------------------------------------------- | ------------------------------------------------------------- |
| `dev`        | `pytest`, `pytest-cov`, `ruff`, `mypy`, `flask`    | Contributing — running tests, lint, type checks.              |
| `nlp`        | `transformers`, `torch`, `sentencepiece`           | LLM-assisted rendering (`--llm`).                             |
| `web`        | `flask`                                            | Running the web UI.                                           |
| `all`        | `dev` + `nlp` + `web`                               | One-shot install for full-stack development.                  |

Example: `pip install -e ".[all]"`.

---

## Quickstart

Turn a short narrative into a neutral report (parties, observed events, events with an unclear person, denials, original wording, unresolved items, timeline and the neutralized narrative):

```bash
ntnrt transform "Officer Smith grabbed me and shouted that I was resisting."
```

The report lists `Officer Smith grabbed Reporter.` as an observed event. It does **not** list "Reporter resisted", because that is what the officer said, not what the narrator says happened.

For the rewritten prose alone, use the `raw` pipeline:

```bash
ntnrt transform "The man attacked her." --pipeline raw
# The man made physical contact with her.
```

Or read from a file or stdin (`-`):

```bash
ntnrt transform path/to/narrative.txt
echo "..." | ntnrt transform -
```

Get the report as JSON for another program. The format is stable and has a [schema](factualreport/schema/result-1.6.json):

```bash
ntnrt transform "..." --format result
```

Every line says where it comes from: `said_in` holds the numbers of its sentences in `sentences`, counted from 1. So a reader can compare a line with what the narrator wrote. Only the Reporter and the narrative as a whole have none. For a person, it is where they are named, not every "he".

An item can have a `certainty`: how the narrator puts it, such as `uncertain` ("maybe he hit me") or `believed` ("I think he hit me"). It names the wording, not how likely the event is. **No `certainty` does not mean that the narrator is certain**, only that no reservation was recognized.

Get NTNRT's working data (atomic statements, entities, events, identifiers, diagnostics). It can change at any time and is not always neutral:

```bash
ntnrt transform "..." --format structured
```

Switch the policy profile, selection mode, or pipeline:

```bash
ntnrt transform "..." --profile law_enforcement --mode timeline --pipeline default
```

A reader unfamiliar with the project can run a transform within minutes using only the commands above.

---

## CLI summary

`ntnrt transform <input> [flags]`. The `<input>` may be a literal string, a path to a text file, or `-` for stdin.

| Flag             | Values                                                                | Default          | Purpose                                                                |
| ---------------- | --------------------------------------------------------------------- | ---------------- | ---------------------------------------------------------------------- |
| `-o, --output`   | path                                                                  | stdout           | Write the rendered output to a file.                                   |
| `--format`       | `text`, `result`, `json`, `ir`, `structured`                          | `text`           | Output format. `result` is stable; the other JSON formats are internal. |
| `--pipeline`     | `default`, `raw`, `structured_only`                                   | `default`        | Which registered pipeline to run.                                      |
| `--profile`      | `base`, `standard`, `law_enforcement`                                 | `law_enforcement`| Policy profile applied at the policy pass.                             |
| `--mode`         | `strict`, `full`, `timeline`, `events`, `recompose`                   | `strict`         | Atom selection mode for structured output.                             |
| `--details` | `inline`, `separate`, `drop`, or per kind | `inline` | [Names, places and numbers](#clean-report): keep, separate or remove. |
| `--details-file` | file | none | Where the separated details go. |
| `--clean-report` | flag                                                                  | off              | Replace names, badge numbers and other identifiers.                    |
| `--llm`          | flag                                                                  | off              | Enable LLM-assisted rendering (requires the `nlp` extra).              |
| `--ai-review`    | flag                                                                  | off              | Let an AI model finish the wording. Its version replaces the report if it keeps the facts. |
| `--ai-review-provider` | `auto`, `claude`, `openai`, `ollama`                          | `auto`           | Reviewer: Anthropic, OpenAI, or a local OpenAI-compatible endpoint (Ollama). |
| `--ai-review-model`    | model name                                                      | provider default | Reviewer model override.                                               |
| `--raw`          | flag                                                                  | off              | Debug: emit raw decomposed IR without rewriting.                       |
| `--no-prose`     | flag                                                                  | off              | Skip prose rendering, return structured data only.                     |
| `--log-level`    | `silent`, `info`, `verbose`, `debug`                                  | `silent`         | Log verbosity (or `NTNRT_LOG_LEVEL`). Logs go to stderr.                |
| `--log-channel`  | comma-separated subset of `pipeline,transform,extract,policy,render,system` | all       | Restrict log output to specific channels.                              |
| `--version`      | flag                                                                  | —                | Print the installed version and exit.                                  |

Run `ntnrt transform --help` for the up-to-date authoritative list.

### From Python

```python
from factualreport import Engine, Options

engine = Engine()  # Create one and reuse it
report = engine.run("Officer Smith grabbed my arm.", Options(clean_report=True))
print(report.text)
print(report.record)  # Versions, rules, options and models that made it
report.to_json()      # The report as data, for other programs

# English only. Another language, no text or more than 100,000 characters is refused:
# report.status == "refused", and report.diagnostics[0].message says why

# Rules for another field: see factualreport/adapters.py
# engine.run(text, Options(profile=load_adapter("housing.yaml")))
```

`factualreport` is the FactualReport Engine, the layer other programs use. It writes no log; set `NTNRT_LOG_LEVEL=info` to get one. Its result format is stable, the reports themselves are pre-alpha: see the [milestone](docs/milestones/engine_milestone.md).

### Clean report

Whoever submits the narrative chooses whether the report may identify people. By default everything stays as told. The rest is one choice, for everything or for each kind:

| Choice | Report | Second part, the **details** |
|---|---|---|
| `inline` (default) | The narrator's words | None |
| `separate` | Labels: "Officer 1 stopped me on Place 1" | Who and what the labels stand for |
| `drop` | Labels | **None. Nobody can bring the names back** |

| Narrative | With labels |
|---|---|
| Officer Greg Hanson, badge number 4821, grabbed me on Elm Street. Hanson laughed. | Officer 1, badge number [Badge 1], grabbed me on Place 1. Officer 1 laughed. |

One word (`"separate"`, `"drop"`) covers the first four kinds. The other three leave the report only if you name them, because a report without dates is hard to use.

| Kind | Examples | Label | Changed by one word |
|---|---|---|---|
| `person` | Names, nicknames | Officer 1, Person 2 | Yes |
| `number` | Badge, case, phone, plate, e-mail, account | [Badge 1] | Yes |
| `organization` | Hospital, school, company, police department | Hospital 1, Company 1 | Yes |
| `place` | Address, street, city | Place 1 | Yes |
| `date` | Date, time, weekday | [Date 1], [Time 1] | No |
| `vehicle` | "a red 2019 Ford Mustang" | Vehicle 1 | No |
| `description` | Age, height, looks, clothes | [Description 1] | No |

| Where | How |
|---|---|
| Web UI | **Names and places**: Keep, Separate, Remove, or a choice for each kind. **Save details** saves the second part |
| Command line | `ntnrt transform narrative.txt --details-file details.json`, with `--details person=separate,date=drop` for a choice |
| Python | `Options(details="separate")`, or `Options(details={"person": "separate", "date": "drop"})` |
| Web API | `"details": "separate"`, or an object as in Python |
| Only names and numbers, dropped | `--clean-report`, `Options(clean_report=True)`, `"clean_report": true` |

```python
from factualreport import Details, Engine, Options

report = Engine().run(text, Options(details="separate"))
report.text                            # "Officer 1, badge number [Badge 1], grabbed me on Place 1."
report.details.to_json()               # Who Officer 1 is. Save it in a file of its own
report.details.join(report.text)       # The report with names
report.details.restore(report.source)  # The narrative exactly as told
```

- **Detection is automatic and misses some.** Words that stayed but could be names are listed at the top of the report. Check those first, then read the rest before you share it.
- The report, its JSON, the record, the logs and the saved history never contain the details.
- The details say who and where, never what somebody is accused of. Kinds that stay in the report are listed in them too, kinds that are dropped are not.
- **The details are a short list of names: protect them better than the report.** A report without them is not anonymous either, because the events can give a person away.
- With `date`, the order of the dates and the number of days between them stay in the report.
- A job that points to one person ("the night manager") stays.

### AI review (optional)

After the rules have generated the report, an AI model can finish the wording. It is **off unless asked for**. When it is on, **the model's version replaces the rules' report**, followed by notes on what it rewrote; the rules' version stays in the trace. Code compares the two versions first: if the model drops or changes a denial, a number, a quotation or who did what, or adds facts, its version is thrown away and the report says why. If the model fails, the rules' report is shown unchanged. This check is good, not perfect ([section 5.20](docs/STATE_OF_NTNRT.md)); compare an AI-finished report with the original. Claude and ChatGPT receive the generated report over the internet; turn on the clean report (above) to keep the names it finds out of it.

| Where | How |
|---|---|
| Web UI | In the **LLM** list, pick Auto, Claude, ChatGPT or Local (Ollama) |
| Command line | `ntnrt transform narrative.txt --ai-review [--ai-review-provider claude\|openai\|ollama\|auto]` |
| Python | `Options(ai_review="claude")` |
| Web API | `"ai_review": true, "ai_review_provider": "ollama"` |

Credentials come from the environment only (`ANTHROPIC_API_KEY`, `OPENAI_API_KEY`; never stored in results, trace or logs). The local provider talks to any OpenAI-compatible endpoint — by default the already-loaded local server (`http://127.0.0.1:8082/v1`, model `gpu-logic`); point `NTNRT_OLLAMA_HOST` at Ollama (`http://localhost:11434`) or another local server, and pick the model with `NTNRT_OLLAMA_MODEL` / `--ai-review-model`. With `--ai-review-provider auto` (or `NTNRT_AI_REVIEW_AUTO=1`): the local server if it answers, so the report stays on your machine; else Claude if its key is set, else OpenAI, else off.

---

## Architecture

The pipeline is a sequence of small, named **passes** (`p00_normalize` → `p90_render_structured`) operating on a typed IR. Each pass is independently testable and has a single responsibility.

- Architecture overview: [`docs/architecture/architecture_guide.md`](docs/architecture/architecture_guide.md)
- Intermediate Representation contract: [`docs/IR_SPEC_v0_1.md`](docs/IR_SPEC_v0_1.md)
- Output schema (YAML): [`docs/schema/ntnrt_output_schema_v0.1.yaml`](docs/schema/ntnrt_output_schema_v0.1.yaml)
- Pipeline pass sources: [`ntnrt/passes/`](ntnrt/passes/)

---

## Run it as a service

`fr serve` works through a queue of narratives, and `fr web` offers it to programs on the same computer, over [`/api/v1`](factualexec/schema/api-1.2.json). On Ubuntu 24.04, one script installs both as systemd services, under a user of their own. Other systems with systemd should work, but have not been tried. It needs `python3-venv` and `redis-server`.

```bash
scripts/install_platform.sh --python 3.14              # only says what it would do
```

```bash
sudo scripts/install_platform.sh --python 3.14 --apply
```

```bash
sudo systemctl enable --now redis-server fr-platform fr-web
```

To update, check out the new version and run the script again. It keeps your settings in `/etc/factualreport/config.toml` and the Python of the last time. How many reports a minute it makes, and with which Python and how many workers: [docs/PERFORMANCE.md](docs/PERFORMANCE.md). Change the services with `systemctl edit`, not in their files.

- **The services cannot reach other computers,** so no narrative leaves this one. If an AI model elsewhere shall work on reports, allow it: `sudo systemctl edit fr-platform`, and there `[Service]` and `IPAddressDeny=`.
- **Run `fr` as the same user:** `sudo -u factualreport /opt/factualreport/.venv/bin/fr --config /etc/factualreport/config.toml status`. As root it would leave files that the services cannot open.
- **It is not for the internet.** The web app for people is a [project of its own](https://github.com/cyberpunk042/factualreport-platform), with a guide for the whole server.

---

## Web UI

A minimal Flask app under [`web/`](web/) exposes the same pipelines via a browser interface, with side-by-side input/output panels and live streaming logs.

```bash
pip install -e ".[web]"
python -m web.server            # serves on http://localhost:5050
```

Then open <http://localhost:5050>. Opening `web/index.html` as a file does not work: the page needs the server.

On **Windows**, double-click [`start-windows.bat`](start-windows.bat) instead. The first time it installs what is missing; every time it starts the server and opens the page. Keep its window open while you use NTNRT.

It listens on your own machine only. It has no login, and it saves narratives as plain files in `web/history/`. Do not expose it to a network. If port 5050 is taken, it says so and stops; set `NTNRT_PORT` to use another one.

Endpoints: `/api/transform`, `/api/transform-stream` (SSE), `/api/history`, `/api/examples`. Source: [`web/server.py`](web/server.py).

---

## Documentation

Start at [`docs/README.md`](docs/README.md) — the canonical documentation index, grouped by audience (users, contributors, implementers, planning, history).

Frequently linked entry points:

- [`docs/STATE_OF_NTNRT.md`](docs/STATE_OF_NTNRT.md) — what really works today, and what does not.
- [`docs/SCOPE_AND_ETHICS.md`](docs/SCOPE_AND_ETHICS.md) — design boundaries and ethical position.
- [`docs/IR_SPEC_v0_1.md`](docs/IR_SPEC_v0_1.md) — Intermediate Representation v0.1.
- [`docs/architecture/architecture_guide.md`](docs/architecture/architecture_guide.md) — architecture overview.
- [`docs/specs/`](docs/specs/) — phase and feature specs.
- [`docs/milestones/road_to_pre_alpha.md`](docs/milestones/road_to_pre_alpha.md) — roadmap to first alpha.
- [`CONTRIBUTING.md`](CONTRIBUTING.md) — development setup, tests, commit format, PR process.
- [`LLM_VS_NLP_POSITIONING.md`](LLM_VS_NLP_POSITIONING.md) — positioning vs. pure-LLM approaches.

`CHANGELOG.md` and `SECURITY.md` are scheduled under the [Docs Foundation](docs/milestones/road_to_pre_alpha.md) initiative.

---

## License

Licensed under the **Apache License 2.0**. See [`LICENSE.md`](LICENSE.md) for the full text.

The word list in `ntnrt/nlp/data/accusations.txt` is derived from WordNet 3.0, Copyright 2006 by Princeton University; its license is in the file.

---

## Closing note

NTNRT is an exploration of how careful process design can let difficult experiences be expressed *without becoming accusations*, and *without requiring individuals to navigate legal complexity on their own*. It does not claim to solve injustice; it demonstrates one way language can be handled more responsibly under constraint.
