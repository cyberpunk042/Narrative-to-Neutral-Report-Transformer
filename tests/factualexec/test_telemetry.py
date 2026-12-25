"""Tests for the OTel exporter (SDD-001 B8e).

The exporter is stdlib-only and best-effort, so these tests never need a real
collector: they build spans/metrics from a temp store, and point ``export_once``
at a local HTTP server that records what it received (and can be made to fail).
"""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any

import pytest

from factualexec.config import (
    AuthConfig,
    Config,
    LLMConfig,
    QueueConfig,
    StoreConfig,
    TelemetryConfig,
)
from factualexec.store import JobStore
from factualexec.telemetry import build_metrics, build_spans, export_once


@pytest.fixture()
def store(tmp_path: Path) -> JobStore:
    s = JobStore(tmp_path)
    s.create_job(
        job_id="job_t", request_id="r", text_fingerprint="sha256:x",
        options={"mode": "report"}, metadata={}, submitted_by="test",
        code_fingerprint="sha256:code",
    )
    s.append_event("job_t", "stage", {"phase": "ntnrt", "stage": "segment",
                                      "index": 3, "total": 31, "elapsed_ms": 5})
    s.append_event("job_t", "llm", {"model": "m", "provider": "p", "outcome": "ok"})
    s.set_status("job_t", "done")
    yield s
    s.close()


def _config(tmp_path: Path, endpoint: str = "") -> Config:
    return Config(
        queue=QueueConfig(workers=1, redis_url="redis://unused", poll_ms=0),
        llm=LLMConfig(),
        store=StoreConfig(data_dir=str(tmp_path)),
        auth=AuthConfig(),
        telemetry=TelemetryConfig(endpoint=endpoint, interval_seconds=1),
    )


# -- span / metric building (no network) ---------------------------------------------


def test_build_spans_job_is_root_stages_are_children(store: JobStore) -> None:
    job = store.get_job("job_t")
    assert job is not None
    spans = build_spans(store, job, store.events("job_t"))
    root = spans[0]
    assert root["name"] == "job job_t"
    assert root["attributes"]["job.status"] == "done"
    assert root["attributes"]["job.code_fingerprint"] == "sha256:code"
    children = spans[1:]
    kinds = {c["attributes"]["event.kind"] for c in children}
    assert kinds == {"stage", "llm"}
    for child in children:
        assert child["parent_span_id"] == root["span_id"]
        assert child["trace_id"] == root["trace_id"]


def test_build_metrics_counts_queue_and_status(store: JobStore) -> None:
    points = build_metrics(store)
    by_name: dict[str, list[dict[str, Any]]] = {}
    for p in points:
        by_name.setdefault(p["name"], []).append(p)
    assert by_name["fr.queue.depth"][0]["value"] == 0  # the job is done, not queued
    status_points = {p["attributes"]["job.status"]: p["value"]
                     for p in by_name["fr.jobs.by_status"]}
    assert status_points["done"] == 1


# -- export_once against a recording server -------------------------------------------


class _Recorder:
    def __init__(self) -> None:
        self.bodies: list[tuple[str, bytes]] = []
        self.server: HTTPServer | None = None
        self.thread: threading.Thread | None = None

    def start(self) -> str:
        recorder = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self) -> None:  # noqa: N802
                length = int(self.headers.get("Content-Length", 0))
                body = self.rfile.read(length)
                recorder.bodies.append((self.path, body))
                self.send_response(200)
                self.send_header("Content-Length", "0")
                self.end_headers()

            def log_message(self, *args: Any) -> None:  # silence
                pass

        self.server = HTTPServer(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        host, port = self.server.server_address[:2]
        return f"http://{host}:{port}"

    def stop(self) -> None:
        if self.server is not None:
            self.server.shutdown()
            self.server.server_close()


def test_export_once_pushes_traces_and_metrics(tmp_path: Path, store: JobStore) -> None:
    recorder = _Recorder()
    url = recorder.start()
    try:
        result = export_once(store, _config(tmp_path, endpoint=url))
        assert result.pushed is True
        assert result.error is None
        assert result.spans >= 3  # root + stage + llm
        assert result.metrics >= 2
        paths = [p for p, _ in recorder.bodies]
        assert "/v1/traces" in paths
        assert "/v1/metrics" in paths
        # The traces body is valid OTLP-shaped JSON with our resource attributes.
        traces_body = next(b for p, b in recorder.bodies if p == "/v1/traces")
        parsed = json.loads(traces_body)
        assert "resourceSpans" in parsed
        attrs = parsed["resourceSpans"][0]["resource"]["attributes"]
        assert {"key": "service.name", "value": {"stringValue": "factualreport-platform"}} in attrs
    finally:
        recorder.stop()


def test_export_once_without_endpoint_is_noop(tmp_path: Path, store: JobStore) -> None:
    result = export_once(store, _config(tmp_path, endpoint=""))
    assert result.pushed is False
    assert "no endpoint" in (result.error or "")


def test_export_once_dead_collector_is_reported_not_raised(tmp_path: Path, store: JobStore) -> None:
    # Port 1 has nothing listening; export must report the failure, never raise.
    result = export_once(store, _config(tmp_path, endpoint="http://127.0.0.1:1"), timeout=1.0)
    assert result.pushed is False
    assert result.error is not None
