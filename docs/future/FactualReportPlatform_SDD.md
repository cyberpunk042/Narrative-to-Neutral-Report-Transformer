# SDD-001 — FactualReport Platform: queue, observability, headless core, CLI

> Status: **draft — awaiting operator approval** (design-first; no code until approved)
> Owner: operator-directed 2026-12-25; agent-authored.
> Decisions locked by operator 2026-12-25 (see §2): Redis queue, operator-set worker count with default, v1 = core + CLI (web later, by bits), shared LLM provider config.

---

## 1. Mission

Turn the Engine from a library that runs one report in front of a caller into a
**platform**: a headless, queued, observable service that tells a user what is
happening, how long it will take, and what it did — for every consumer, UI or not.

The platform is the *interface over the Engine* (`docs/future/FactualReport.md`
§3.3, §8). The Engine stays the asset. The platform adds:

1. **A queue** — jobs wait in line, visibly, with position and ETA.
2. **Observability & traceability** — one persisted event log per job; every
   stage, every duration, the code fingerprint, the outcome. Audit-grade.
3. **A progress model** — the user's ask, made concrete: queue position →
   NTNRT split by process/stage → optional LLM phase, each with its own state.
4. **Headless-first delivery** — core → CLI now; TUI and web later, rendered
   from the same event log.
5. **IaC as the deployment layer** — systemd + install script first; broader
   IaC (Terraform/Ansible) only if multi-node ever becomes real.

## 2. Locked decisions (operator, 2026-12-25)

| # | Decision | Verdict |
|---|----------|---------|
| 1 | Queue substrate | **Redis** — chosen not only for the job queue but as the shared cache/infrastructure the platform will reuse for auth/IdP and other services. |
| 2 | Worker concurrency | **In config with a proper default** (not a RAM-budget computation). Default sized from this machine's profile: see §5.2. |
| 3 | v1 scope | **Core + CLI now. Web later — long, by bits, once ready.** The existing `web/server.py` demo is not in scope for rework; the platform replaces its one-shot model when its turn comes. |
| 4 | LLM provider config | **Yes** — reuse the cockpit hot-swap shape (`provider/model/temperature` + per-consumer enable) as the platform's settings semantics, so one settings file governs both. |

## 3. Architecture

```
┌────────────────────────────────────────────────────────────┐
│  consumers: CLI (v1) · TUI (later) · web (later) · API     │
│  all read the SAME job event log; all submit to the queue  │
├────────────────────────────────────────────────────────────┤
│  fr-platform daemon                                        │
│  ├─ submit: validate → persist job → enqueue (Redis)       │
│  ├─ workers (N, config): dequeue → run Engine.run()        │
│  │    with phase-event reporting (§6)                      │
│  └─ recorder: append-only event log per job (§7)           │
├────────────────────────────────────────────────────────────┤
│  Redis  ── job queue (streams) + shared cache (§9)         │
│  factualreport.Engine ── unchanged public API              │
│  ntnrt ── unchanged                                        │
└────────────────────────────────────────────────────────────┘
```

**Rule of construction:** the Engine and ntnrt keep their current public APIs
untouched. The platform is a consumer of the Engine, never a refactor of it.
Progress reporting is added as an *optional callback* on `Engine.run()`
(§6.1) — the only touch point, deliberately thin.

## 4. Redis: role and discipline

- **Job queue**: Redis Streams (`XADD`/`XREADGROUP` per worker group).
  Consumer groups give at-least-once delivery and pending-entry visibility
  (a crashed worker's job is visible and reclaimable — `XAUTOCLAIM`).
- **Not the source of truth**: every job and event is *also* persisted in the
  SQLite job store (§7). Redis losing its state never loses a report or an
  audit trail; the daemon can rebuild queue state from the store.
- **Shared cache** (decision 1): the same Redis instance is the platform's
  cache plane — auth/IdP sessions, model-availability checks, rate-limit
  counters live there later. Namespacing: `fr:queue:*`, `fr:cache:*`.
- **Deployment**: Redis runs as its own systemd service, loopback-only by
  default. No persistence requirement for queue correctness (store is truth),
  but AOF on is a cheap safety net for cache warm state.

## 5. Job model

### 5.1 Job states

```
queued → accepted → running(ntnrt: stage i/n)
                   → running(llm: rephrase|review|guard)   [if enabled]
                   → done | refused | failed | cancelled
```

`refused` is a first-class outcome (empty/too-long/non-English text) — it is
the Engine's existing contract, surfaced, not an error.

### 5.2 Workers (decision 2)

- `workers: <int>` in config, **default 2**.
- Rationale for the default: this machine profile — 5k chars <1s, 80k ~14s;
  each worker holds one spaCy pipeline in memory (~hundreds of MB with the
  grammar models); 2 workers keeps the box usable for interactive work while
  batch runs. Operators on bigger boxes raise it; the config key is documented
  with the memory-per-worker caveat.
- Workers are **processes**, not threads: spaCy memory is per-process and the
  Engine already refuses to share state between requests.
- **As built (0.15.0):** until then they were threads, against this line. Now they
  are processes, or threads on a free-threaded Python without its lock (operator,
  2026-12-26: "we can use both threads and processes depending on the need"). The
  installer writes the number of cores less one. Numbers: `docs/PERFORMANCE.md`.

## 6. Progress model (the operator's ask, made concrete)

### 6.1 What the user sees

```
fr watch <job-id>
  #3 in queue · est. wait 40s
  ── running ─────────────────────────────
  NTNRT  stage 4/7  segmentation·parse·classification·clean▸details
         62% · elapsed 8s · est. remaining 5s
  LLM    rephrase ✓ · review running · guard pending
```

- **Queue position + ETA**: position from the order of the jobs; the time
  from the length of the text and the box's pace per character, learned from
  the last ten jobs that were done (`factualexec/progress.py`, as built in
  0.11.1).
- **NTNRT split by process**: the `ntnrt.pipelines` stages, reported one by
  one. Stage boundaries exist in the pipeline already; workers emit an event
  at each.
- **LLM phase**: rephrase and review as distinct sub-phases, plus **guard**
  (`ai/guard.py`) as its own visible step. A guard rejection is shown as
  `guard ✗ fell back to rules' report` — never silent, per the guard's own
  contract ("prefers rejecting a good version to accepting a wrong one").

### 6.2 Mechanism

- `Engine.run()` gains an optional `progress: Callable[[PhaseEvent], None]`
  keyword (default `None` — library callers see zero change). Workers pass a
  recorder; the SSE stream (web, later) and the CLI both consume the same
  events.
- Events are thin: `{job_id, phase, stage, state, t_elapsed, meta}`. The
  Engine's internals do not otherwise change.

## 7. Observability & traceability — one event log

**Append-only, per-job, in SQLite** (`<data>/jobs/events.sqlite`, or one
table per deployment):

| event | fields |
|---|---|
| `submitted` | job_id, options snapshot, text fingerprint, submitted_by, code_fingerprint |
| `queued/dequeued` | position, wait_ms |
| `stage` | phase, stage i/n, duration_ms |
| `llm` | model, provider, outcome (ok/failed/guard_rejected), tokens if known |
| `completed` | status, total_ms, report_id, code_fingerprint |

Already-free foundations reused:
- `request_id` flows through every Engine log line (existing).
- `record.py` `code_fingerprint()` — **which rules version made which
  report** is already stampable; the event log carries it.
- `ntnrt.core.logging` per-pass logs exist; the event log is their durable,
  structured, queryable form.

**OpenTelemetry later, not now**: the event log's shape (spans with
parent/child = job → phase → stage) is OTel-shaped, so an exporter can be
added without redesign. But v1 ships no OTel dependency — sovereignty-clean
means no collector requirement.

**Retention**: events are kept (they are the audit trail); reports kept per
existing `web/history` conventions; a `fr gc` command deletes reports, and
the narratives of jobs that ended, after configurable days, never events.
With `[store].delete_automatically = true`, `fr serve` does the same every
hour. `fr delete <job-id>` and `DELETE /api/v1/jobs/<id>` do it at once for one
job. One thing in the log goes too: the message of an error, because it can hold
words of the narrative. The kind of error stays.

## 8. Headless (and why it is primary, not fallback)

- **Batch is a queue workload by definition**: the CFPB archive alone is
  145k complaints. `fr submit --batch <file>` walks it; no UI anywhere.
- **Middleware-first** (`FactualReport.md` §8): the platform's honest form is
  daemon + queue + API. UIs are consumers.
- **Appliance/CI**: installed boxes behind systemd, no display; eval runs and
  regression-tape checks run headless against the same daemon.
- The daemon runs with `fr serve` (foreground) or as a systemd unit (§10).
  Everything else is a client of it — `fr` works against a remote daemon too
  (URL in config), which is the first step to multi-node without a redesign.

## 9. CLI (v1 surface — the "IDP" feel)

```
fr serve [--config]              # daemon: queue workers + recorder
fr submit <file|-> [--options]   # job in, id out (--wait to block on result)
fr status [job-id]               # one job, or the queue overview
fr watch <job-id>                # live phases + progress bar (§6)
fr history [-n]                  # recent jobs from the event log
fr cancel <job-id>
fr models                        # LLM availability: probe configured providers
fr config get|set                # settings (§9.1); hot-swap for LLM keys
fr delete <job-id>               # its report, names and narrative, now
fr gc [--days]                   # age out old reports and narratives, never events
```

### 9.1 Config (`~/.config/fr/config.toml`)

```toml
[queue]
workers = 2            # decision 2: proper default, operator-settable
redis_url = "redis://127.0.0.1:6379/0"

[llm]                  # decision 4: cockpit hot-swap shape, one settings file
provider = "anthropic"          # anthropic | openai | ollama | off
model = "claude-sonnet-4-5"
temperature = 0.2
# per-consumer enable stays per-request (Options already carries AI_REVIEW);
# this block is the daemon default when a request does not specify.

[store]
data_dir = "~/.local/share/fr"
report_retention_days = 30      # events never expire
delete_automatically = false    # true: `fr serve` deletes after that time
```

Settings semantics mirror the cockpit rule: an unknown value is an error,
never a silent default (same posture as `Options`).

## 10. IaC (deployment layer)

- **v1**: two systemd units (`fr-platform.service` for `fr serve`,
  `fr-web.service` for `fr web`), a user of their own, and an install script
  that also updates (0.10.1). Same discipline as the sovereign-os installed-box pattern:
  idempotent, inspect-first, no whole-file surprises.
- **Later, only if needed**: Ansible for fleet, Terraform for cloud. Named
  here so the CLI's "build, manage, update" story has a home, not built now.
- **Update path**: `fr update` = pip install from the repo + restart unit +
  report code_fingerprint change. The event log makes post-update diffs
  explainable (old reports vs new fingerprint).

## 11. Build order (bits, as directed)

| Bit | Deliverable | Depends on |
|-----|-------------|-----------|
| **B1** | Job store + event recorder + Redis queue primitives (submit/dequeue/claim), no Engine touch | — |
| **B2** | Worker process running `Engine.run()` with progress callback; §6.1 event emission | B1 |
| **B3** | CLI: `serve`, `submit`, `status`, `watch`, `cancel` | B2 |
| **B4** | `history`, `models`, `config`, `gc` | B3 |
| **B5** | systemd unit + install script (IaC v1) | B3 |
| **B6** | Batch mode (`--batch`) | B3 |
| later | TUI (renders event log) · web platform (by bits, replaces `web/server.py` one-shot) · OTel exporter · auth/IdP on the Redis cache plane | B4+ |

Each bit lands with tests and stays usable; nothing in B1–B3 changes the
Engine's public behavior for library callers.

## 12. Risks / honest notes

- **Redis as a hard dependency of the daemon** (accepted by decision 1): a
  down Redis stops submissions. Mitigation: queue state rebuildable from the
  store; `fr status` reports Redis health explicitly rather than hanging.
- **Guard visibility**: the progress UI must never imply the LLM's wording
  made it into the report unless the guard passed. Shown as its own step.
- **Two sessions / double work**: per the standing lesson from this week's
  milestone work — check `origin/main` and open PRs before any B-bit starts.
- **The other session's domain** (rules/detection) is untouched by this SDD;
  platform work is in `factualreport/` + new `platform/` code only.

## 13. Non-goals (v1)

- No public speech forum, no auth surface beyond what IdP needs come later
  (named as a Redis-cache consumer, not built).
- No multi-node orchestration; single daemon per node, remote-capable client.
- No verdicts, no truth claims — the platform inherits the Engine's posture
  exactly (format discipline, not judgment).