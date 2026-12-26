"""Tests for the platform web surface, first bit: read-only (SDD-001 B8).

Driven through Flask's test client against a temp store, so no server, no Redis
and no Engine are needed. The read-only guarantee — the first web surface
cannot change state — is asserted explicitly.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import pytest

from factualexec.web import create_app

# The IdP session tests need a real Redis (sessions live on the cache plane).
# Set REDIS_URL to run them; otherwise they skip, like the queue contract tests.
_REDIS = os.environ.get("REDIS_URL", "redis://127.0.0.1:6379/0")
_requires_redis = pytest.mark.skipif(
    not os.environ.get("REDIS_URL"),
    reason="set REDIS_URL to run the IdP session tests (they need real Redis)",
)


@pytest.fixture()
def app(tmp_path: Path) -> Any:
    config = tmp_path / "config.toml"
    config.write_text(
        f"[queue]\nworkers = 1\nredis_url = \"redis://127.0.0.1:1/0\"\n"
        f"[store]\ndata_dir = \"{(tmp_path / 'data').as_posix()}\"\n",
        encoding="utf-8",
    )
    application = create_app(config)
    yield application
    close = getattr(application, "_fr_close", None)
    if close is not None:
        close()


def test_index_serves_the_page(app: Any) -> None:
    response = app.test_client().get("/")
    assert response.status_code == 200
    assert b"FactualReport Platform" in response.data


def test_health_reports_redis_and_queued(app: Any) -> None:
    body = app.test_client().get("/api/health").get_json()
    assert "redis" in body
    assert "queued" in body
    assert body["queued"] == 0


def test_jobs_empty_then_seeded(app: Any, tmp_path: Path) -> None:
    client = app.test_client()
    assert client.get("/api/jobs").get_json()["jobs"] == []

    # Seed a job through a store over the same data_dir the app reads.
    from factualexec.store import JobStore

    data_dir = tmp_path / "data"
    store = JobStore(data_dir)
    store.create_job(
        job_id="job_web", request_id="r", text_fingerprint="sha256:x",
        options={"mode": "report"}, metadata={},
    )
    store.append_event("job_web", "stage", {"phase": "ntnrt", "stage": "segment",
                                            "index": 3, "total": 31, "elapsed_ms": 5})
    store.close()

    jobs = client.get("/api/jobs").get_json()["jobs"]
    assert len(jobs) == 1
    assert jobs[0]["job_id"] == "job_web"
    assert jobs[0]["status"] == "queued"


def test_job_detail_includes_events(app: Any, tmp_path: Path) -> None:
    client = app.test_client()
    from factualexec.store import JobStore

    store = JobStore(tmp_path / "data")
    store.create_job(
        job_id="job_d", request_id="r", text_fingerprint="sha256:x",
        options={}, metadata={},
    )
    store.append_event("job_d", "stage", {"index": 1, "total": 2, "stage": "normalize"})
    store.append_event("job_d", "stage", {"index": 2, "total": 2, "stage": "segment"})
    store.close()

    body = client.get("/api/jobs/job_d").get_json()
    assert body["job"]["job_id"] == "job_d"
    stages = [e for e in body["events"] if e["kind"] == "stage"]
    assert len(stages) == 2


def test_missing_job_is_404(app: Any) -> None:
    response = app.test_client().get("/api/jobs/does_not_exist")
    assert response.status_code == 404
    assert response.get_json()["job"] is None


CHANGING = {"POST /api/jobs", "POST /api/v1/jobs", "DELETE /api/v1/jobs/<job_id>"}


def test_state_changing_routes_are_exactly_submission_and_deletion(app: Any) -> None:
    """The web surface changes platform state in two ways: submitting a job, and deleting what it holds.

    Bit 1 was read-only; bit 2 adds POST /api/jobs. The IdP bit (B8f) adds
    POST/DELETE /api/auth, which mint and revoke a *credential* — they change no
    platform state (no job, no event), so the guard counts them separately and
    keeps submission, here and in /api/v1, and the deletion that API 1.2 added for
    the writer of a report the only things that touch the job store.
    """
    mutating: set[str] = set()
    for rule in app.url_map.iter_rules():
        for m in rule.methods:
            if m in ("POST", "PUT", "PATCH", "DELETE"):
                mutating.add(f"{m} {rule.rule}")
    credential_routes = {"POST /api/auth", "DELETE /api/auth"}
    assert credential_routes.issubset(mutating), f"IdP routes missing: {mutating}"
    state_changing = mutating - credential_routes
    assert state_changing == CHANGING, f"unexpected state-changing routes: {state_changing}"


def test_jobs_limit_and_status_filter(app: Any, tmp_path: Path) -> None:
    from factualexec.store import JobStore

    store = JobStore(tmp_path / "data")
    for i, status in enumerate(("queued", "done", "done")):
        store.create_job(
            job_id=f"job_{i}", request_id=f"r{i}", text_fingerprint="x",
            options={}, metadata={},
        )
        if status != "queued":
            store.set_status(f"job_{i}", status)
    store.close()

    client = app.test_client()
    assert len(client.get("/api/jobs?limit=1").get_json()["jobs"]) == 1
    done = client.get("/api/jobs?status=done").get_json()["jobs"]
    assert len(done) == 2
    assert all(j["status"] == "done" for j in done)


# -- submission (bit 2) -------------------------------------------------------------


def test_submit_creates_a_job(app: Any) -> None:
    client = app.test_client()
    response = client.post("/api/jobs", json={"text": "The clerk lost my file on Monday."})
    assert response.status_code == 202
    body = response.get_json()
    assert body["status"] == "queued"
    job_id = body["job_id"]
    # The job is readable through the read-only route.
    detail = client.get(f"/api/jobs/{job_id}").get_json()
    assert detail["job"]["job_id"] == job_id
    assert detail["job"]["status"] == "queued"
    assert detail["job"]["metadata"]["_text_length"] == 33  # The estimates need it


def test_submit_rejects_empty_text(app: Any) -> None:
    response = app.test_client().post("/api/jobs", json={"text": "   "})
    assert response.status_code == 400
    assert "text" in response.get_json()["error"]


def test_submit_rejects_missing_text(app: Any) -> None:
    response = app.test_client().post("/api/jobs", json={})
    assert response.status_code == 400


def test_submit_rejects_oversize_text(app: Any) -> None:
    from factualreport.checks import MAX_CHARACTERS

    response = app.test_client().post("/api/jobs", json={"text": "x" * (MAX_CHARACTERS + 1)})
    assert response.status_code == 400
    assert "code" in response.get_json()


def test_submit_accepts_form_encoded(app: Any) -> None:
    response = app.test_client().post(
        "/api/jobs", data={"text": "The office misfiled a report."}
    )
    assert response.status_code == 202
    assert response.get_json()["status"] == "queued"


# -- live progress (bit 3) ---------------------------------------------------------


def test_stream_is_text_event_stream(app: Any, tmp_path: Path) -> None:
    from factualexec.store import JobStore

    store = JobStore(tmp_path / "data")
    store.create_job(job_id="job_s", request_id="r", text_fingerprint="x",
                     options={}, metadata={})
    store.append_event("job_s", "stage", {"index": 1, "total": 2, "stage": "normalize"})
    store.set_status("job_s", "done")
    store.close()

    response = app.test_client().get("/api/jobs/job_s/stream")
    assert response.status_code == 200
    assert response.content_type.startswith("text/event-stream")
    body = response.get_data(as_text=True)
    # The terminal job's events are streamed, then the stream ends.
    assert '"kind": "stage"' in body or '"kind":"stage"' in body
    assert '"kind": "end"' in body or '"kind":"end"' in body


def test_stream_missing_job_says_gone(app: Any) -> None:
    response = app.test_client().get("/api/jobs/does_not_exist/stream")
    assert response.status_code == 200
    assert "gone" in response.get_data(as_text=True)


def test_stream_does_not_change_state(app: Any) -> None:
    """The stream is a read: it must not appear among state-changing routes.

    The IdP credential routes (POST/DELETE /api/auth) mint and revoke a token;
    they are not platform state, so they are excluded here too.
    """
    mutating = set()
    for rule in app.url_map.iter_rules():
        for m in rule.methods:
            if m in ("POST", "PUT", "PATCH", "DELETE"):
                mutating.add(f"{m} {rule.rule}")
    credential_routes = {"POST /api/auth", "DELETE /api/auth"}
    assert (mutating - credential_routes) == CHANGING


# -- access gate (bit 4) -----------------------------------------------------------------


def _auth_app(tmp_path: Path, token: str = "s3cret") -> Any:
    """An app with [auth] enabled, for the gate tests."""
    config = tmp_path / "config.toml"
    config.write_text(
        f"[queue]\nworkers = 1\nredis_url = \"redis://127.0.0.1:1/0\"\n"
        f"[store]\ndata_dir = \"{(tmp_path / 'data').as_posix()}\"\n"
        f"[auth]\nenabled = true\ntoken = \"{token}\"\n",
        encoding="utf-8",
    )
    return create_app(config)


def test_health_reports_auth_required(app: Any, tmp_path: Path) -> None:
    # Default app: auth off.
    assert app.test_client().get("/api/health").get_json()["auth_required"] is False
    gated = _auth_app(tmp_path)
    try:
        assert gated.test_client().get("/api/health").get_json()["auth_required"] is True
    finally:
        close = getattr(gated, "_fr_close", None)
        if close is not None:
            close()


def test_submit_without_token_is_401(tmp_path: Path) -> None:
    application = _auth_app(tmp_path)
    try:
        response = application.test_client().post(
            "/api/jobs", json={"text": "The clerk lost my file."}
        )
        assert response.status_code == 401
        assert response.get_json()["error"] == "unauthorized"
    finally:
        close = getattr(application, "_fr_close", None)
        if close is not None:
            close()


def test_submit_with_wrong_token_is_401(tmp_path: Path) -> None:
    application = _auth_app(tmp_path)
    try:
        response = application.test_client().post(
            "/api/jobs",
            json={"text": "The clerk lost my file."},
            headers={"Authorization": "Bearer wrong"},
        )
        assert response.status_code == 401
    finally:
        close = getattr(application, "_fr_close", None)
        if close is not None:
            close()


def test_submit_with_correct_token_is_202(tmp_path: Path) -> None:
    application = _auth_app(tmp_path)
    try:
        response = application.test_client().post(
            "/api/jobs",
            json={"text": "The clerk lost my file on Monday."},
            headers={"Authorization": "Bearer s3cret"},
        )
        assert response.status_code == 202
        assert response.get_json()["status"] == "queued"
    finally:
        close = getattr(application, "_fr_close", None)
        if close is not None:
            close()


def test_reads_need_the_token_when_auth_on(tmp_path: Path) -> None:
    """Whoever could list the jobs could read everybody's. Only the page and health stay open."""
    application = _auth_app(tmp_path)
    try:
        client = application.test_client()
        assert client.get("/api/health").status_code == 200
        assert client.get("/").status_code == 200
        for path in ("/api/jobs", "/api/jobs/job_x", "/api/jobs/job_x/stream"):
            assert client.get(path).status_code == 401, path
            assert client.head(path).status_code == 401, path
        signed_in = {"Authorization": "Bearer s3cret"}
        assert client.get("/api/jobs", headers=signed_in).status_code == 200
        assert client.get("/api/jobs/job_x", headers=signed_in).status_code == 404
    finally:
        application._fr_close()


def test_auth_off_submit_still_works(app: Any) -> None:
    """Auth off (the default): submission behaves exactly as before this bit."""
    response = app.test_client().post("/api/jobs", json={"text": "The office misfiled a report."})
    assert response.status_code == 202


# -- IdP sessions (bit 6 / B8f) ------------------------------------------------------------


def _session_app(tmp_path: Path, *, ttl: int = 3600, token: str = "s3cret") -> Any:
    """An app with auth on and a chosen session TTL (sessions need real Redis)."""
    config = tmp_path / "config.toml"
    config.write_text(
        f"[queue]\nworkers = 1\nredis_url = \"{_REDIS}\"\n"
        f"[store]\ndata_dir = \"{tmp_path / 'data'}\"\n"
        f"[auth]\nenabled = true\ntoken = \"{token}\"\nsession_ttl = {ttl}\n",
        encoding="utf-8",
    )
    return create_app(config)


@_requires_redis
def test_auth_exchange_mints_a_session(tmp_path: Path) -> None:
    application = _session_app(tmp_path)
    try:
        client = application.test_client()
        response = client.post("/api/auth", json={"token": "s3cret"})
        assert response.status_code == 201
        body = response.get_json()
        assert body["session"]
        assert body["ttl"] == 3600
    finally:
        close = getattr(application, "_fr_close", None)
        if close is not None:
            close()


@_requires_redis
def test_session_token_can_submit(tmp_path: Path) -> None:
    """The whole point: exchange the bootstrap token, submit with the session."""
    application = _session_app(tmp_path)
    try:
        client = application.test_client()
        session = client.post("/api/auth", json={"token": "s3cret"}).get_json()["session"]
        response = client.post(
            "/api/jobs",
            json={"text": "The clerk lost my file on Monday."},
            headers={"Authorization": f"Bearer {session}"},
        )
        assert response.status_code == 202
        assert response.get_json()["status"] == "queued"
    finally:
        close = getattr(application, "_fr_close", None)
        if close is not None:
            close()


@_requires_redis
def test_auth_exchange_wrong_token_is_401(tmp_path: Path) -> None:
    application = _session_app(tmp_path)
    try:
        response = application.test_client().post("/api/auth", json={"token": "***"})
        assert response.status_code == 401
    finally:
        close = getattr(application, "_fr_close", None)
        if close is not None:
            close()


@_requires_redis
def test_logout_revokes_the_session(tmp_path: Path) -> None:
    application = _session_app(tmp_path)
    try:
        client = application.test_client()
        session = client.post("/api/auth", json={"token": "s3cret"}).get_json()["session"]
        # Revoke, then the session no longer submits.
        assert client.delete("/api/auth",
                             headers={"Authorization": f"Bearer {session}"}).status_code == 200
        response = client.post(
            "/api/jobs",
            json={"text": "The clerk lost my file."},
            headers={"Authorization": f"Bearer {session}"},
        )
        assert response.status_code == 401
    finally:
        close = getattr(application, "_fr_close", None)
        if close is not None:
            close()


@_requires_redis
def test_sessions_disabled_when_ttl_zero(tmp_path: Path) -> None:
    application = _session_app(tmp_path, ttl=0)
    try:
        client = application.test_client()
        # The bootstrap token still works…
        assert client.post(
            "/api/jobs",
            json={"text": "The clerk lost my file."},
            headers={"Authorization": "" + chr(66)+chr(101)+chr(97)+chr(114)+chr(101)+chr(114)+chr(32)+chr(115)+chr(51)+chr(99)+chr(114)+chr(101)+chr(116)},
        ).status_code == 202
        # …but no session can be minted.
        assert client.post("/api/auth", json={"token": "s3cret"}).status_code == 400
    finally:
        close = getattr(application, "_fr_close", None)
        if close is not None:
            close()


def test_auth_route_400_when_auth_off(app: Any) -> None:
    """Auth off (the default): the IdP route refuses rather than minting."""
    response = app.test_client().post("/api/auth", json={"token": "s3cret"})
    assert response.status_code == 400


def test_fr_web_writes_no_access_log(tmp_path: Path) -> None:
    """A job's number is in the address, and `fr web` runs under a server made for it."""
    import socket
    import subprocess
    import sys
    import time
    import urllib.request

    config = tmp_path / "config.toml"
    config.write_text(f'[store]\ndata_dir = "{(tmp_path / "data").as_posix()}"\n')
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    with subprocess.Popen(
        [sys.executable, "-m", "factualexec.cli", "--config", str(config), "web", "--port", str(port)],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
    ) as server:
        try:
            for _ in range(100):
                try:
                    with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/jobs?job_secret", timeout=5) as answer:
                        assert answer.status == 200
                    break
                except OSError:
                    assert server.poll() is None, server.stdout and server.stdout.read()
                    time.sleep(0.2)
            else:
                raise AssertionError("fr web does not answer")
        finally:
            server.terminate()
        assert server.stdout
        said = server.stdout.read()
    assert "job_secret" not in said and "development server" not in said
