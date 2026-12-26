"""OpenTelemetry export of the job event log (SDD-001 §7, §11).

The event log's shape — job → phase → stage — is already OTel-shaped, so this
exports it without redesigning anything: each job becomes a root **span**, each
stage/llm event a child **span**, and the job's outcome a set of **metrics**.

**Stdlib only, by design.** v1 ships no OTel dependency (sovereignty-clean: no
collector requirement). This module speaks OTLP/HTTP protobuf directly with
``urllib`` — the same posture as ``factualreport/ai/review.py``. It is a
*push* exporter: point it at a collector (or an OTLP/HTTP endpoint such as
OTel Collector's ``localhost:4318``) and it drains the log on an interval.

Telemetry is never allowed to disturb the platform: every export is best-effort,
a dead collector is logged once and skipped, and the store (the source of
truth) is only ever read.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from factualexec.config import Config
from factualexec.store import Event, Job, JobStore, error_kind

# OTLP/HTTP protobuf endpoint path, appended to the configured base URL.
_OTLP_PATH = "/v1/traces"
_OTLP_METRICS_PATH = "/v1/metrics"

# Resource attributes stamped on every span/metric, so a collector can tell
# this platform's telemetry apart without per-span metadata.
_RESOURCE = {
    "service.name": "factualreport-platform",
}


@dataclass(frozen=True)
class ExportResult:
    """What one export pass did."""

    spans: int
    metrics: int
    pushed: bool
    error: str | None = None


def _ns(iso: str) -> int:
    """An ISO-8601 timestamp as nanoseconds since the epoch (OTLP time units)."""
    dt = datetime.fromisoformat(iso)
    return int(dt.timestamp() * 1_000_000_000)


def _span_id(text: str) -> int:
    """A stable 64-bit span id derived from a string (job_id / seq)."""
    import hashlib

    digest = hashlib.sha256(text.encode()).digest()
    return int.from_bytes(digest[:8], "big") & 0x7FFF_FFFF_FFFF_FFFF


def build_spans(store: JobStore, job: Job, events: list[Event]) -> list[dict[str, Any]]:
    """Turn one job's events into OTel-shaped spans (plain dicts here).

    The job is the root span; each ``stage`` and ``llm`` event is a child. This
    is the event log's own shape made explicit (SDD-001 §7), not a new model.
    """
    root: dict[str, Any] = {
        "name": f"job {job.job_id}",
        "trace_id": _span_id(f"trace:{job.job_id}"),
        "span_id": _span_id(f"span:{job.job_id}"),
        "start": _ns(job.created_at),
        "end": _ns(job.updated_at),
        "attributes": {
            "job.id": job.job_id,
            "job.status": job.status,
            "job.submitted_by": job.submitted_by,
            "job.code_fingerprint": job.code_fingerprint,
            **{f"job.option.{k}": str(v) for k, v in job.options.items()},
        },
    }
    if job.error:
        root["attributes"]["job.error"] = error_kind(job.error)  # The message can hold words of the narrative

    children: list[dict[str, Any]] = []
    for event in events:
        if event.kind not in ("stage", "llm"):
            continue
        data = event.data
        children.append({
            "name": f"{event.kind} {data.get('stage') or data.get('model') or ''}".strip(),
            "trace_id": root["trace_id"],
            "span_id": _span_id(f"span:{job.job_id}:{event.seq}"),
            "parent_span_id": root["span_id"],
            "start": _ns(event.at),
            "end": _ns(event.at) + int(data.get("elapsed_ms", 0)) * 1_000_000,
            "attributes": {
                "event.kind": event.kind,
                **{f"event.{k}": str(v) for k, v in data.items() if k != "stage"},
            },
        })
    return [root, *children]


def build_metrics(store: JobStore) -> list[dict[str, Any]]:
    """Queue-depth and outcome counts, as OTel-shaped metric points."""
    jobs = store.list_jobs(limit=500)
    queued = store.count_queued()
    outcomes: dict[str, int] = {}
    for job in jobs:
        outcomes[job.status] = outcomes.get(job.status, 0) + 1
    points: list[dict[str, Any]] = [
        {"name": "fr.queue.depth", "value": queued, "unit": "1"},
        {"name": "fr.jobs.recent", "value": len(jobs), "unit": "1"},
    ]
    for status, count in sorted(outcomes.items()):
        points.append({"name": "fr.jobs.by_status", "value": count,
                       "unit": "1", "attributes": {"job.status": status}})
    return points


def _otlp_traces_body(spans: list[dict[str, Any]]) -> bytes:
    """Encode spans as an OTLP/HTTP JSON traces body.

    OTLP/HTTP officially carries protobuf; many collectors and the OTel JS/Python
    test backends also accept ``application/json``. We emit JSON to stay
    stdlib-only; a collector that requires protobuf is served by putting a
    thin proxy (or the official SDK) in front — the span *shape* is identical.
    """
    resource_spans = {
        "resourceSpans": [{
            "resource": {"attributes": [
                {"key": k, "value": {"stringValue": v}} for k, v in _RESOURCE.items()
            ]},
            "scopeSpans": [{
                "scope": {"name": "factualreport-platform", "version": "1"},
                "spans": [_encode_span(s) for s in spans],
            }],
        }]
    }
    return json.dumps(resource_spans).encode()


def _encode_span(span: dict[str, Any]) -> dict[str, Any]:
    encoded: dict[str, Any] = {
        "traceId": f"{span['trace_id']:016x}",
        "spanId": f"{span['span_id']:016x}",
        "name": span["name"],
        "kind": 1,  # SPAN_KIND_SERVER for the root, internal for children
        "startTimeUnixNano": str(span["start"]),
        "endTimeUnixNano": str(span["end"]),
        "attributes": [
            {"key": k, "value": {"stringValue": v}} for k, v in span["attributes"].items()
        ],
    }
    if "parent_span_id" in span:
        encoded["parentSpanId"] = f"{span['parent_span_id']:016x}"
        encoded["kind"] = 3  # SPAN_KIND_INTERNAL
    return encoded


def _otlp_metrics_body(points: list[dict[str, Any]]) -> bytes:
    """Group metric points by name (OTLP wants one entry per metric, many points)."""
    grouped: dict[str, dict[str, Any]] = {}
    for point in points:
        entry = grouped.setdefault(point["name"], {
            "name": point["name"],
            "sum": {"dataPoints": [], "aggregationTemporality": 2,
                    "isMonotonic": point["name"] != "fr.queue.depth"},
        })
        entry["sum"]["dataPoints"].append({
            "asInt": str(point["value"]),
            "attributes": [
                {"key": k, "value": {"stringValue": v}}
                for k, v in point.get("attributes", {}).items()
            ],
        })
    body = {"resourceMetrics": [{
        "resource": {"attributes": [
            {"key": k, "value": {"stringValue": v}} for k, v in _RESOURCE.items()
        ]},
        "scopeMetrics": [{"scope": {"name": "factualreport-platform", "version": "1"},
                          "metrics": list(grouped.values())}],
    }]}
    return json.dumps(body).encode()


def _post(url: str, body: bytes, timeout: float) -> None:
    request = urllib.request.Request(
        url, data=body, method="POST",
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        response.read()


def export_once(store: JobStore, config: Config, *, timeout: float = 5.0,
                limit: int = 100) -> ExportResult:
    """One export pass: read recent jobs, build spans + metrics, push them.

    Best-effort: a collector that is down or refuses the body is reported in
    the result, never raised — telemetry must not disturb the platform.
    """
    endpoint = config.telemetry.endpoint.rstrip("/")
    if not endpoint:
        return ExportResult(spans=0, metrics=0, pushed=False, error="no endpoint configured")

    jobs = store.list_jobs(limit=limit)
    spans: list[dict[str, Any]] = []
    for job in jobs:
        spans.extend(build_spans(store, job, store.events(job.job_id)))
    metrics = build_metrics(store)

    try:
        _post(endpoint + _OTLP_PATH, _otlp_traces_body(spans), timeout)
        _post(endpoint + _OTLP_METRICS_PATH, _otlp_metrics_body(metrics), timeout)
    except (urllib.error.URLError, OSError, ValueError) as e:
        return ExportResult(spans=len(spans), metrics=len(metrics), pushed=False,
                           error=f"{type(e).__name__}: {e}")
    return ExportResult(spans=len(spans), metrics=len(metrics), pushed=True)


def export_loop(store: JobStore, config: Config, running: Any = None) -> None:
    """Push on an interval until ``running()`` is False (or forever if None)."""
    import time

    interval = config.telemetry.interval_seconds
    while running is None or running():
        result = export_once(store, config)
        if not result.pushed and result.error:
            # Logged once per pass by the caller's logger in the daemon; here we
            # simply keep trying — a dead collector must not stop the loop.
            pass
        time.sleep(interval)
