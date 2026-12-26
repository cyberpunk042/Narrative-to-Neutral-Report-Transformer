"""
The FactualReport Platform web surface — bits 1–4: read-only dashboard,
submission, live progress, and an access gate.

A small Flask app over the job store and event log: the queue at a glance, the
job list, one job's stage-by-stage timeline, and a form to submit a narrative
(POST /api/jobs). It reads the same SQLite event log the CLI and TUI read, and
submits through the same factualexec.submit the CLI uses, so it adds no new
plumbing and no discipline can drift (SDD-001 §9, "web later, by bits").

It is separate from ``web/server.py`` (the NTNRT one-shot transform demo) on
purpose: the demo transforms text in front of a caller, the platform shows what
the daemon is doing. They do not share code or routes.

Run it with::

    fr web [--config path] [--port 8000]

Flask, served by waitress: both come with the `web` extra.
"""

from __future__ import annotations

import json
import secrets
import sys
from dataclasses import asdict
from typing import Any

from factualexec.config import Config, load_config
from factualexec.queue import RedisQueue
from factualexec.store import Event, Job, JobStore

try:
    from flask import Flask, Response, jsonify, request
except ImportError as e:  # pragma: no cover - dependency guard
    raise ImportError("The platform web surface needs Flask: pip install flask") from e


THREADS = 16


def _sse(payload: dict[str, Any]) -> str:
    """One server-sent event: a JSON payload line, then the blank separator."""
    return f"data: {json.dumps(payload)}\n\n"


def _authorized(config: Config, request: Any, sessions: Any = None) -> bool:
    """Does this request carry a valid credential, or need none?

    Auth off (the default): every request is allowed, so a platform that says
    nothing about auth behaves exactly as before. Auth on: the request must
    carry ``Authorization: Bearer <token>`` that is either the bootstrap token
    (``[auth].token``) or a live IdP session (SDD-001 §11). The comparison is
    ``secrets.compare_digest`` so a wrong token cannot be probed a byte at a
    time; tokens are never logged or returned.
    """
    if not config.auth.enabled:
        return True
    header = request.headers.get("Authorization", "")
    if not header.startswith("Bearer "):
        return False
    presented = header[len("Bearer "):]
    if secrets.compare_digest(presented, config.auth.token):
        return True
    return sessions is not None and sessions.valid(presented)


# The page is served from here, so there is no cross-origin access and CORS
# stays off — the same discipline as web/server.py.
_HTML = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>FactualReport Platform</title>
<style>
  :root { color-scheme: light dark; }
  body { font-family: ui-monospace, SFMono-Regular, Menlo, monospace; margin: 0;
         background: Canvas; color: CanvasText; }
  header { padding: 12px 16px; border-bottom: 1px solid color-mix(in srgb, CanvasText 20%, transparent);
           display: flex; gap: 16px; align-items: baseline; flex-wrap: wrap; }
  header h1 { font-size: 16px; margin: 0; }
  .pill { padding: 2px 8px; border-radius: 999px; font-size: 12px;
          border: 1px solid color-mix(in srgb, CanvasText 30%, transparent); }
  .ok { color: #2e7d32; } .bad { color: #c62828; } .wait { color: #f9a825; }
  main { display: grid; grid-template-columns: minmax(280px, 1fr) 1.4fr; gap: 0; height: calc(100vh - 53px - 90px); }
  #submit { display: flex; gap: 8px; padding: 10px 16px; align-items: center;
            border-bottom: 1px solid color-mix(in srgb, CanvasText 20%, transparent); }
  #submit textarea { flex: 1; font: inherit; background: Canvas; color: CanvasText;
                     border: 1px solid color-mix(in srgb, CanvasText 30%, transparent); border-radius: 4px; padding: 6px; }
  #submit select, #submit button { font: inherit; background: Canvas; color: CanvasText;
                     border: 1px solid color-mix(in srgb, CanvasText 30%, transparent); border-radius: 4px; padding: 6px 10px; }
  #submit button { cursor: pointer; }
  #jobs { overflow-y: auto; border-right: 1px solid color-mix(in srgb, CanvasText 20%, transparent); }
  .job { padding: 8px 12px; border-bottom: 1px solid color-mix(in srgb, CanvasText 10%, transparent);
         cursor: pointer; display: flex; justify-content: space-between; gap: 8px; }
  .job:hover { background: color-mix(in srgb, CanvasText 8%, transparent); }
  .job.sel { background: color-mix(in srgb, CanvasText 14%, transparent); }
  .jid { opacity: .85; } .st { font-size: 12px; }
  #detail { overflow-y: auto; padding: 12px 16px; }
  #detail h2 { font-size: 14px; margin: 0 0 8px; }
  .bar { height: 14px; border-radius: 4px; background: color-mix(in srgb, CanvasText 15%, transparent);
         overflow: hidden; margin: 8px 0; }
  .bar > div { height: 100%; background: #2e7d32; }
  .stage { font-size: 12px; opacity: .85; padding: 1px 0; }
  .err { color: #c62828; font-size: 12px; }
  .muted { opacity: .6; font-size: 12px; }
</style>
</head>
<body>
<header>
  <h1>FactualReport Platform</h1>
  <span class="pill" id="redis">redis: …</span>
  <span class="pill" id="queued">queued: …</span>
  <span class="muted">refreshes every 2s</span>
</header>
<div id="authbar" style="display:none; padding:8px 16px; gap:8px; align-items:center;
     border-bottom:1px solid color-mix(in srgb, CanvasText 20%, transparent);">
  <input id="token" type="password" placeholder="API token" style="font:inherit; flex:1;
         background:Canvas; color:CanvasText; border:1px solid color-mix(in srgb, CanvasText 30%, transparent);
         border-radius:4px; padding:6px;">
  <button id="login" type="button" style="font:inherit; background:Canvas; color:CanvasText;
         border:1px solid color-mix(in srgb, CanvasText 30%, transparent); border-radius:4px; padding:6px 10px; cursor:pointer;">Sign in</button>
  <span class="muted" id="auth-note">required to submit and to see jobs</span>
</div>
<form id="submit">
  <textarea id="text" rows="3" placeholder="Paste a narrative…"></textarea>
  <select id="mode">
    <option value="report">report</option>
    <option value="structured">structured</option>
    <option value="raw">raw</option>
  </select>
  <button type="submit">Submit</button>
  <span class="muted" id="submit-note"></span>
</form>
<main>
  <div id="jobs"></div>
  <div id="detail"><p class="muted">Select a job to see its timeline.</p></div>
</main>
<script>
let selected = null;
let sessionToken = null;
let authRequired = false;
const $ = (id) => document.getElementById(id);

// Present the session when there is one, else the token the user typed.
function auth() {
  const credential = sessionToken || $("token").value;
  return credential ? {"Authorization": "Bearer " + credential} : {};
}
async function j(url) {
  const r = await fetch(url, { headers: auth() });
  if (r.status === 401) throw new Error("sign in first");
  return r.json();
}

function statusClass(s) {
  if (s === "done") return "ok";
  if (s === "failed" || s === "cancelled") return "bad";
  return "wait";
}

async function refreshHeader() {
  const h = await j("/api/health");
  $("redis").textContent = "redis: " + (h.redis ? "up" : "DOWN");
  $("redis").className = "pill " + (h.redis ? "ok" : "bad");
  $("queued").textContent = "queued: " + h.queued;
  authRequired = h.auth_required;
  $("authbar").style.display = h.auth_required ? "flex" : "none";
}

async function refreshJobs() {
  const { jobs } = await j("/api/jobs?limit=100");
  const box = $("jobs");
  const prev = box.scrollTop;
  box.innerHTML = "";
  for (const job of jobs) {
    const div = document.createElement("div");
    div.className = "job" + (job.job_id === selected ? " sel" : "");
    div.innerHTML = `<span class="jid">${job.job_id}</span>` +
      `<span class="st ${statusClass(job.status)}">${job.status}</span>`;
    div.onclick = () => { selected = job.job_id; refreshJobs(); refreshDetail(); };
    box.appendChild(div);
  }
  box.scrollTop = prev;
}

let stream = null;
let streamJob = null;

function renderDetail(job, events) {
  const box = $("detail");
  if (!job) { box.innerHTML = '<p class="muted">Job not found.</p>'; return; }
  const stages = events.filter(e => e.kind === "stage");
  let pct = 0, bar = "";
  if (stages.length) {
    const last = stages[stages.length - 1].data;
    pct = last.total ? Math.round(last.index / last.total * 100) : 0;
    bar = `<div class="bar"><div style="width:${pct}%"></div></div>` +
          `<div class="muted">${last.index}/${last.total} stages · ${pct}%</div>`;
  }
  // The progress model (SDD-001 §6.1): position, est. wait, est. remaining.
  const p = job.progress || {};
  let prog = "";
  if (p.position != null) {
    prog += `<div class="muted">#${p.position} in queue` +
      (p.wait_ms != null ? ` · est. wait ${Math.round(p.wait_ms / 1000)}s` : "") + "</div>";
  }
  if (p.stage_total) {
    prog += `<div class="muted">NTNRT stage ${p.stage_index}/${p.stage_total}` +
      (p.stage_name ? ` ${p.stage_name}` : "") +
      (p.elapsed_ms != null ? ` · elapsed ${Math.round(p.elapsed_ms / 1000)}s` : "") +
      (p.remaining_ms != null ? ` · est. remaining ${Math.round(p.remaining_ms / 1000)}s` : "") + "</div>";
  }
  const recent = stages.slice(-14).map(e =>
    `<div class="stage">stage ${e.data.index}/${e.data.total} &nbsp; ${e.data.stage}</div>`).join("");
  const err = job.error ? `<div class="err">error: ${job.error}</div>` : "";
  box.innerHTML = `<h2>${job.job_id} — <span class="${statusClass(job.status)}">${job.status}</span></h2>` +
    bar + prog + recent + err +
    `<div class="muted">created ${job.created_at}${job.finished_at ? " · finished " + job.finished_at : ""}</div>`;
}

function openStream(jobId) {
  if (authRequired) return;  // An EventSource cannot send the credential; the poll does
  if (stream) { stream.close(); stream = null; }
  if (streamJob === jobId && stream) return;
  streamJob = jobId;
  const es = new EventSource("/api/jobs/" + encodeURIComponent(jobId) + "/stream");
  stream = es;
  es.onmessage = (ev) => {
    let msg;
    try { msg = JSON.parse(ev.data); } catch { return; }
    if (msg.kind === "event") {
      // Re-render from the fetched detail so status + events stay consistent.
      j("/api/jobs/" + encodeURIComponent(jobId)).then(d => renderDetail(d.job, d.events));
    } else if (msg.kind === "end" || msg.kind === "gone") {
      es.close(); stream = null;
      refreshJobs();
    }
  };
  es.onerror = () => { /* the poll below covers gaps; EventSource retries */ };
}

async function refreshDetail() {
  if (!selected) return;
  const d = await j("/api/jobs/" + encodeURIComponent(selected));
  renderDetail(d.job, d.events);
  openStream(selected);
}

async function tick() {
  try { await refreshHeader(); await refreshJobs(); await refreshDetail(); }
  catch (e) { /* the daemon may be restarting; try again next tick */ }
}

// IdP sign-in: exchange the bootstrap token for a session (SDD-001 §11).
// The session is kept in memory for the page's life; every request presents it.
document.getElementById("login").addEventListener("click", async () => {
  const note = $("auth-note");
  note.textContent = "signing in…";
  try {
    const r = await fetch("/api/auth", {
      method: "POST", headers: {"Content-Type": "application/json"},
      body: JSON.stringify({ token: $("token").value }),
    });
    const body = await r.json();
    if (r.ok) {
      sessionToken = body.session;
      note.textContent = "signed in (session for " + body.ttl + "s)";
    } else {
      note.textContent = "sign-in failed: " + (body.error || r.status);
    }
  } catch (e) { note.textContent = "sign-in failed: " + e; }
});

document.getElementById("submit").addEventListener("submit", async (ev) => {
  ev.preventDefault();
  const note = document.getElementById("submit-note");
  const text = document.getElementById("text").value;
  const mode = document.getElementById("mode").value;
  note.textContent = "submitting…";
  try {
    const r = await fetch("/api/jobs", {
      method: "POST", headers: {"Content-Type": "application/json",
        ...auth()},
      body: JSON.stringify({ text, mode }),
    });
    const body = await r.json();
    if (r.ok) {
      note.textContent = "queued: " + body.job_id;
      document.getElementById("text").value = "";
      selected = body.job_id;
    } else {
      note.textContent = "error: " + (body.error || r.status);
    }
  } catch (e) { note.textContent = "error: " + e; }
  tick();
});

tick();
setInterval(tick, 2000);
</script>
</body>
</html>
"""


def create_app(config_path: str | None = None) -> Any:
    """Build the Flask app over the store and queue the config describes."""
    config: Config = load_config(config_path)
    store = JobStore(config.store.data_dir)
    queue = RedisQueue(config.queue.redis_url)
    from factualexec.api_v1 import blueprint
    from factualexec.sessions import SessionStore

    sessions = SessionStore(queue, config.auth.session_ttl)
    app = Flask(__name__)
    app.register_blueprint(blueprint(
        config, store, queue, lambda: _authorized(config, request, sessions)
    ))

    @app.before_request
    def gate_reads() -> Any:
        """With auth on, whoever has no credential cannot list or read jobs either."""
        if request.method != "POST" and request.path.startswith("/api/jobs") and not _authorized(
            config, request, sessions
        ):
            return jsonify({"error": "unauthorized"}), 401
        return None

    def _job_dict(job: Job) -> dict[str, Any]:
        data = asdict(job)
        # The store holds no narrative, only a fingerprint; nothing to redact.
        return data

    def _progress_for(job: Job) -> dict[str, Any]:
        """The progress model (SDD-001 §6.1) for one job, over its own log."""
        from factualexec.progress import progress, progress_dict

        p = progress(store, job, store.events(job.job_id), config.queue.workers)
        return progress_dict(p)

    def _event_dict(event: Event) -> dict[str, Any]:
        return {"seq": event.seq, "at": event.at, "kind": event.kind, "data": event.data}

    @app.route("/")
    def index() -> Any:
        return _HTML

    @app.route("/api/health")
    def health() -> Any:
        return jsonify({"redis": queue.healthy(), "queued": store.count_queued(),
                        "auth_required": config.auth.enabled})

    @app.route("/api/jobs")
    def jobs() -> Any:
        limit = min(int(request.args.get("limit", 50)), 500)
        status = request.args.get("status")
        rows = store.list_jobs(limit=limit, status=status)
        # One estimate shared by the whole listing, not one per job.
        from factualexec.progress import estimate, progress, progress_dict

        estimates = estimate(store, config.queue.workers)
        out = []
        for job in rows:
            data = _job_dict(job)
            data["progress"] = progress_dict(
                progress(store, job, store.events(job.job_id), config.queue.workers, estimates))
            out.append(data)
        return jsonify({"jobs": out})

    @app.route("/api/jobs/<job_id>")
    def job_detail(job_id: str) -> Any:
        job = store.get_job(job_id)
        if job is None:
            return jsonify({"job": None, "events": []}), 404
        after = int(request.args.get("after", 0))
        events = store.events(job_id, after_seq=after)
        return jsonify({"job": _job_dict(job), "events": [_event_dict(e) for e in events],
                        "progress": _progress_for(job)})

    @app.route("/api/jobs/<job_id>/stream")
    def job_stream(job_id: str) -> Any:
        """Server-sent events: a job's timeline as it happens.

        Streams the job's events from the store as they are appended, so a
        watching page sees stage i/n move without polling. Ends when the job
        reaches a terminal status. The store is the source of truth, so this
        reads the same log the CLI's ``fr watch`` reads — no new plumbing.
        """
        import time as _time

        def generate() -> Any:
            last_seq = 0
            idle = 0
            while True:
                job = store.get_job(job_id)
                if job is None:
                    yield _sse({"kind": "gone", "job_id": job_id})
                    return
                for event in store.events(job_id, after_seq=last_seq):
                    last_seq = event.seq
                    idle = 0
                    yield _sse({"kind": "event", **_event_dict(event)})
                if job.terminal:
                    yield _sse({"kind": "end", "status": job.status})
                    return
                _time.sleep(0.4)
                idle += 1
                # Keep the connection alive with a comment line every few idle
                # ticks so proxies do not close it.
                if idle % 5 == 0:
                    yield ": keep-alive\n\n"

        response = Response(generate(), mimetype="text/event-stream")
        response.headers["Cache-Control"] = "no-cache"
        response.headers["X-Accel-Buffering"] = "no"  # do not buffer through nginx
        return response

    @app.route("/api/jobs", methods=["POST"])
    def submit_job() -> Any:
        """Submit a narrative as a job. The first state-changing route.

        Body: JSON {"text": ..., "mode": ..., "selection": ..., "ai_review": ...}
        or form-encoded text. The narrative is validated with the Engine's own
        input guard, then handed to factualexec.submit — the same path the CLI
        uses, so the discipline cannot drift (SDD-001 §7, §4).
        """
        from factualexec.submit import submit
        from factualreport.checks import MAX_CHARACTERS, why_not

        if not _authorized(config, request, sessions):
            return jsonify({"error": "unauthorized"}), 401

        data = request.get_json(silent=True) or {}
        if not data:
            data = {"text": request.form.get("text", "")}
        text = data.get("text", "")
        if not isinstance(text, str) or not text.strip():
            return jsonify({"error": "a non-empty 'text' is required"}), 400

        reason = why_not(text, MAX_CHARACTERS)
        if reason:
            code, message = reason
            return jsonify({"error": message, "code": code}), 400

        options = {
            "mode": data.get("mode", "report"),
            "selection": data.get("selection", "strict"),
        }
        # Only an explicit ai_review goes into the request; without it the worker
        # applies the daemon's [llm] config as the default (SDD-001 decision 4).
        if data.get("ai_review") is not None:
            options["ai_review"] = data["ai_review"]
        job_id = submit(store, queue, config, text, options, submitted_by="web")
        return jsonify({"job_id": job_id, "status": "queued"}), 202

    @app.route("/api/auth", methods=["POST"])
    def auth() -> Any:
        """Exchange the bootstrap token for an IdP session (SDD-001 §11).

        Body: {"token": ***} — the static ``[auth].token``. Returns a session
        token to present as ``Authorization: Bearer <session>`` until its TTL.
        This is a state-CHANGING route in the sense that it mints a credential,
        but it changes no platform state (no job, no event): the guard test
        counts it separately. When sessions are off (``session_ttl = 0``) or
        auth is off, this returns 404/400 rather than minting anything.
        """
        if not config.auth.enabled:
            return jsonify({"error": "auth is not enabled"}), 400
        if not sessions.enabled:
            return jsonify({"error": "sessions are disabled"}), 400
        data = request.get_json(silent=True) or {}
        presented = data.get("token", "")
        if not isinstance(presented, str) or not secrets.compare_digest(
            presented, config.auth.token
        ):
            return jsonify({"error": "unauthorized"}), 401
        session = sessions.issue()
        if session is None:
            return jsonify({"error": "could not issue a session (cache plane down?)"}), 503
        return jsonify({"session": session, "ttl": config.auth.session_ttl}), 201

    @app.route("/api/auth", methods=["DELETE"])
    def logout() -> Any:
        """Revoke the presented session early (logout). Best-effort."""
        if not config.auth.enabled or not sessions.enabled:
            return jsonify({"error": "sessions are disabled"}), 400
        header = request.headers.get("Authorization", "")
        if header.startswith("Bearer "):
            sessions.revoke(header[len("Bearer "):])
        return jsonify({"ok": True}), 200

    def close() -> None:
        store.close()
        queue.close()

    app.teardown_appcontext(lambda _e: None)
    app._fr_close = close  # type: ignore[attr-defined]
    return app


def run_web(config_path: str | None = None, host: str = "127.0.0.1", port: int = 8000) -> int:
    """Entry point for ``fr web``. Blocks until interrupted."""
    try:
        import waitress
    except ImportError:
        print("web: needs waitress: pip install waitress", file=sys.stderr)
        return 2

    app = create_app(config_path)
    print(f"FactualReport Platform on http://{host}:{port}", flush=True)
    try:
        # No access log: a job's number is in the address. Whoever watches a job holds a thread
        waitress.serve(app, host=host, port=port, threads=THREADS, ident=None, _quiet=True)
    finally:
        close = getattr(app, "_fr_close", None)
        if close is not None:
            close()
    return 0
