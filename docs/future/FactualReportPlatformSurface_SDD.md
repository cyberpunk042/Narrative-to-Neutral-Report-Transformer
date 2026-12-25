# SDD-003 — The Platform's Real Surface: a web app, passwordless, designed around what the platform is for

> Status: **draft — awaiting operator approval** (design-first; no code until approved)
> Owner: operator-directed 2026-12-25 ("the platform will not look like this at all… a real web app with SSR"); agent-authored, humbly.
> Builds on: SDD-001 (the platform beneath), `FactualReport.md` (the vision), the improvement list's evidence.
> A job will be made for the Claude AI session to take the build over; this doc is the design it should not have to guess at.

## 0. What the operator said, verbatim, so nothing is lost

- "8732 is the admin panel, the platform will not look like this at all."
- "we will make a job for the claude ai to take over."
- "we will use a passwordless mechanism with email or sms temporary passwords and auto-refresh sessions."
- "its going to require thinking about the UI/UX truly and deeply for what this platform is meant to be, not only an API with an interface but a real web app with SSR."
- On auth configuration: "based on if its configured or not. if none of both are configured then its no auth / dev."
- On this doc: "do not think yourself better in any angle so be humble and do your best."

## 1. Humility first — what this doc is and is not

This is a design draft written by one agent in one sitting, for a product whose
vision the operator holds and this doc only paraphrases. It is **not** the final
word on UX, on stack, or on scope. Every section below is a proposal to be
argued with, corrected, or thrown out. What it tries to protect is the operator's
four statements above; where it disagrees with them, it is wrong.

It also inherits the project's hardest-won lesson: **measure before building.**
The events milestone died because a table was guessed at; the progress model was
built late and nearly missed. So this SDD puts a measurement inside the build
(§7), not after it.

## 2. What the platform is for (the UX north star)

`FactualReport.md` §1: FactualReport is **not** a free-speech platform. It is
infrastructure that turns narrative into neutral, structured, auditable reports —
"format discipline, not judgment." The product surface must embody that, not
fight it:

1. **The report is the product.** Everything in the UI serves one moment: a
   person reads a neutral report and can trust it. No dashboards-as-decoration.
2. **Trust is the feature.** The person must be able to see *why* the report says
   what it says: which rules ran, which code version, what the model did or didn't
   change, what was kept apart, what is still missing. The event log already holds
   this; the UI must surface it, not hide it behind "AI magic."
3. **Neutrality is a posture, not a verdict.** The UI never implies the platform
   judged anyone. PLEASE CHECK entries are "here is what the writer claimed and
   what we could not verify" — never "this person is guilty."
4. **The input is sensitive.** Narratives are first-person complaints: abuse,
   fraud, assault, financial harm. The UI must feel like a place that handles
   that carefully — no gamification, no streaks, no "fun" copy, no dark patterns
   that keep people "engaged."
5. **Headless is the primary consumer** (SDD-001 §8). The web app is one consumer
   of the same event log the CLI reads. It must never become the *only* way in.

## 3. The two surfaces (and they are different products)

| | **Admin panel (8732, exists)** | **The platform surface (this SDD)** |
|---|---|---|
| Who | The operator / ops | End users: complainants, caseworkers, integrators |
| What | Queue, jobs, progress, health, gc, config | Submit a narrative, watch it, read the report, audit it |
| Auth | Operator's choice (today: token gate; can stay) | Passwordless (§5) |
| Stack | Flask, server-rendered-once, poll | SSR web app (§6) |
| Fate | Stays as the wrench | The product |

The admin panel is **not** deprecated and **not** merged into the product. It is
the ops tool. The product surface is a separate app over the same daemon and the
same event log. (This keeps the red-line rule: nothing existing is overwritten.)

## 4. The experience, step by step (the deep UI/UX thinking)

Walked as a first-time user, then a returning one, then an auditor.

### 4.1 First contact — "I have something to report"

- **One field, one button.** A large, calm text area. "Tell us what happened, in
  your words." No forms full of metadata before the person can speak. The platform
  normalizes; it does not interrogate.
- **No account wall at the first sentence.** If auth is configured (§5), the
  person can *write* and *see what will happen* before proving who they are; the
  wall comes at **submit**, not at the door. (If auth is off — dev — there is no
  wall at all.) This is the single most important UX decision in the doc: the
  person's trust starts with being heard, not with being checked.
- **Honest expectations before submit.** A short, plain statement (the
  acknowledgment model, `FactualReport.md` §6): your words will be normalized;
  tone and framing are not preserved; the report may differ in wording while
  keeping the facts; the platform does not endorse or validate; you can revise.
  Not a legal modal — a sentence or two, in the person's language, shown once and
  remembered.
- **What happens next, stated plainly.** "Your report is being prepared. You can
  watch it move through the stages, or close this page and come back — your
  reference is <id>." The progress model (B9) is already built; the product uses
  it as *reassurance*, not as a tech demo.

### 4.2 While it runs — "is it still alive?"

- **The progress model, humanized.** Not "stage 4/31 package" but "Preparing your
  report — reading what happened (4 of 31 steps)." The stage names are already
  meaningful; the UI translates them into what the *person* cares about: it is
  reading, it is separating names, it is checking claims. Elapsed and estimated
  remaining come from B9.
- **The LLM phase is its own visible step**, including when the guard rejects a
  rewrite: "A draft was suggested; it changed the facts, so we kept the
  rules-only report." Never silent (the guard's own contract). This is trust made
  visible.
- **No fake progress, no spinner theater.** If a stage is slow, say so. The
  platform's honesty is its brand.

### 4.3 The report — "what did I get?"

- **The report is the page.** Neutral, structured, sectioned (parties, account
  summary, observed events, denials, PLEASE CHECK, sentences without a listed
  event). Readable in a browser, printable, and downloadable (JSON + text).
- **Every label is traceable.** "Officer 1" → why it was labeled, what it stands
  for (if details were kept apart), which rule. The `details=separate` round trip
  means the person can hold both the report and the key; the UI should offer the
  key explicitly when it exists.
- **PLEASE CHECK is presented as care, not accusation.** "These are claims the
  writer made that we could not verify. They are listed so no one repeats them as
  fact." Each entry names the words that counted (the `because` field already
  exists). No red-alert-style alarm styling; calm, neutral, factual.
- **The gaps are shown.** "These sentences tell of something we could not list as
  an event" (step 1 of the events milestone). The platform's honesty about what
  it *misses* is part of the product. A report that pretends to be complete would
  be a lie; the UI must not let it look complete.

### 4.4 After — "I need to come back / I need to prove it"

- **A reference, not a password.** The job id is the person's handle. With auth,
  it is bound to their session/email; without, it is a bearer reference (the
  person keeps it). "Come back with your reference" works across devices.
- **The audit trail is a person-visible thing.** Every job has: when it was
  submitted, which code version made it (code_fingerprint), what each stage did,
  what the model did or didn't change, and the final report. An "audit view" that
  an auditor (or the person themselves) can read. This is the event log, rendered
  for humans — the platform's real differentiator.
| **The revision path.** `FactualReport.md` §6: "Revision is expected if the
  output does not reflect the user's intended factual claims." The product must
  make revising easy: re-submit against the same reference, see the old and new
  side by side, keep both in the audit trail. Not a "delete and start over."

### 4.5 What the UI must NOT be

- Not a chatbot. No "assistant" persona, no conversational framing.
- Not a moderation queue. No "approve/reject" verbs; the platform does not judge.
- Not a social surface. No feeds, no likes, no public profiles.
- Not a black box. No "AI decided" without the trace.
- Not dark-patterned. No engagement metrics, no retention hooks, no "are you sure
  you want to leave" on the one place that matters (leaving with your reference).

## 5. Auth: passwordless, configured-or-dev (the operator's model, made concrete)

**The rule, verbatim from the operator:** email or SMS temporary passwords, with
auto-refreshing sessions; and "based on if its configured or not. if none of both
are configured then its no auth / dev."

### 5.1 The three modes (one config block, no silent defaults)

| Mode | Config | Behaviour |
|---|---|---|
| **dev** | nothing configured | No auth. The platform behaves exactly as today. Clearly labeled as dev in the UI footer so nobody mistakes it for production. |
| **email** | `[auth].email` configured | Temporary password by email; session auto-refreshes. |
| **sms** | `[auth].sms` configured | Temporary password by SMS; session auto-refreshes. |

If **both** email and sms are configured, that is an operator choice (both
available, or a priority) — the doc proposes **both offered, person picks**, but
flags it as a decision for the operator. If **neither** is configured, dev mode:
no auth, and the UI says so. There is no half-state where auth is "on" but
nothing is configured — that is a config error, refused at load (the project's
existing posture: unknown/invalid config is an error, never a silent default).

### 5.2 The flow (email or SMS, same shape)

1. Person enters their email/phone at the submit wall (§4.1).
2. Platform sends a **temporary password** (a short code, single-use, short TTL —
   propose 10 minutes) via the configured channel.
3. Person enters the code; platform verifies it (constant-time, single-use,
   rate-limited per address/number to stop probing).
4. On success, platform issues a **session** (§5.3) and the submit proceeds.
5. The temporary password is dead after one use. It is never logged.

### 5.3 Auto-refreshing sessions

- A session is a token with a TTL (propose: 30 minutes idle, 12 hours absolute).
- **Auto-refresh:** while the person is active, the session renews itself (the
  app pings; the server extends the TTL). Idle past the TTL → logged out, and the
  reference (§4.4) is how they come back. This is the "auto-refresh sessions" the
  operator asked for: nobody types credentials mid-work.
- Sessions live on the **Redis cache plane** (`fr:cache:sessions:*`, already
  reserved and first occupied by B8f). Redis is cache, not truth: losing it logs
  people out, never loses a job or an audit trail. The existing SessionStore
  (B8f) is the seed; it grows refresh + email/sms issuance.
- **Fails closed:** if the cache plane is down, the temporary-password path still
  works (it is the bootstrap); a dead Redis logs people out, it does not lock them
  out of re-authenticating.

### 5.4 What auth must never do

- Never leak whether an address/number is registered (same response either way).
- Never log the code, the phone, or the email in the event log or reports.
- Never gate the *reading* of a report the person already holds a reference to
  (the reference is the credential for their own report; auth gates *submitting*
  and *auditing*, per §4.4 — exact split is a decision for the operator).
- Never become a reason the platform is unusable: if the email/SMS channel is
  down, the person is told plainly ("we cannot send a code right now; try again
  or contact the operator") — not a silent hang.

### 5.5 Sovereignty note

Email is sovereignty-clean: the operator can run their own SMTP (or use the
box's). SMS needs a provider (Twilio and similar) — a dependency and a cost, and
it leaves the box. The project's posture (sovereignty-clean, no heavy cloud deps)
suggests **email as the primary path, SMS as an optional add-on** — but this is
the operator's call, flagged not decided.

## 6. The stack: a real web app with SSR

The operator said "a real web app with SSR," not "an API with an interface."
Honest reading of what that requires, proposed (not decreed):

- **Server-side rendering, real routes.** Pages rendered on the server (the
  report page, the submit page, the audit view, the login wall), navigable by URL,
  back-button-correct, work without JavaScript for the core path (progressive
  enhancement: JS adds live progress on top, but the report reads without it).
- **Why not the current Flask-poll page:** it is a single page that polls; it is
  fine for an admin panel, but it is not "a real web app." SSR gives real URLs,
  real history, real accessibility, and a report that is a *document*, not a
  widget.
- **Stack proposal (humbly, for the operator/Claude session to confirm):** a
  server-rendered Python web app (the repo is Python; adding a node/React stack
  would be a second language and a second sovereignty risk). Concretely: keep
  Flask or move to a small SSR-friendly framework, render the report/submit/audit
  pages server-side, and use the existing SSE stream (B8c) + a thin progressive-
  enhancement layer for live progress. **No heavy frontend framework** unless the
  operator wants one — the project's posture is sovereignty-clean and small.
- **The daemon and event log are untouched.** This is a consumer of the same
  store the CLI and admin panel read (SDD-001's rule of construction: the platform
  is a consumer of the Engine, never a refactor of it).
- **It is a separate app from the admin panel** (§3), sharing the daemon, not the
  codebase's Flask page.

**Open for the operator / Claude session:** exact framework, whether the admin
panel moves to the same stack, and whether SSR is server-rendered-Python or a
hybrid. This doc proposes the *shape* (SSR, real routes, progressive enhancement,
no heavy framework by default) and leaves the *tooling* to whoever builds it.

## 7. Measurement inside the build (the project's hard-won lesson)

The events milestone died because a table was guessed at before it was measured.
So this SDD does not promise the product works — it promises it will be measured:

- **The auth flow is tested against a real channel** (a test SMTP / a mocked SMS
  gateway), not just a fake — the B1 lesson (fakeredis hid 3 real bugs; real
  Redis found them). The email path gets a real-transport test.
- **The UX is measured on real narratives**, not invented ones: the step-4 blind
  narratives and the CFPB archive exist. A person (or the operator) walks the
  first-contact → report → audit path on real text and says what is wrong.
- **A go/no-go, fixed in advance** (the milestone discipline): before building the
  full product, a **walking-skeleton** — submit → watch → report, with dev-mode
  auth and email auth — is built and walked on real narratives. If the walk shows
  the experience is not trustworthy (the person cannot tell what happened, or the
  report feels like a black box), the design is corrected before the audit view,
  revision path, and SMS are built. The skeleton is the measurement; the product
  follows it.

## 8. Build order (bits, as directed — the Claude session's job starts here)

| Bit | Deliverable | Depends on | Gate |
|-----|-------------|-----------|------|
| **P1** | Walking skeleton: SSR submit page → daemon → progress (B9) → SSR report page. Dev-mode auth (no auth). Walked on real narratives. | SDD-001 store/queue/progress | The §7 walk: a person can submit, watch, and read a real report without confusion |
| **P2** | Email temporary-password auth + auto-refresh sessions on the Redis cache plane. Test SMTP. | P1 | Real-transport test; the §5.4 never-do list holds |
| **P3** | Audit view (event log, human-rendered) + reference-based return + revision path. | P1 | An auditor can read why a report says what it says |
| **P4** | SMS temporary-password path (optional add-on, operator's call on the provider). | P2 | Same shape as P2, real/mocked gateway test |
| **P5** | Trust polish: acknowledgment model, gaps shown, PLEASE CHECK presented as care, print/download. | P1–P3 | The §4.5 "must NOT be" list holds on review |

Each bit lands as its own PR, fetched-first against `origin/main` and checked
against open PRs before any work starts (the standing lesson, repeated at every
bit). The admin panel (8732) is untouched throughout.

## 9. Risks / honest notes

- **This is one agent's draft of the operator's vision.** §2 and §4 are the
  operator's product in this doc's words; if they read wrong, the doc is wrong.
  The Claude session that takes the build should treat §2/§4 as the contract and
  everything else as proposal.
- **SMS is a sovereignty cost.** Flagged in §5.5; the operator decides.
- **SSR is a real build, not a reskin.** §6 is honest that this is a second app,
  not a tweak to the Flask page. It is also the right call for "a real web app."
- **The walking skeleton is the discipline, not a formality.** If P1's walk fails,
  P2–P5 do not start. That is the whole point of §7.
- **Two sessions.** This surface is new ground (neither session has built it); the
  fetch-first + open-PRs rule applies at every bit, and the admin panel stays
  untouched so there is nothing to collide with.

## 10. Non-goals

- No public speech forum, no verdicts, no moderation (inherited from SDD-001 §13
  and `FactualReport.md` §7).
- No mobile-native app (the SSR app is responsive; native is downstream).
- No multi-tenant / public hosting in v1 (single box, middleware-first).
- No replacement of the admin panel or the CLI (both stay; this is a third
  consumer of the same event log).
