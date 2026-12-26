"""The platform's HTTP API for other programs, version 1.

The FactualReport web app is a separate program in a separate repository
(SDD-003). This is the only way it reaches the daemon: it never opens the store
or Redis. ``factualexec/schema/api-1.2.json`` (OpenAPI) is the promise.

Rules for a change, as for the result format:

- A new route, optional field or error code raises the minor number.
- Removing or renaming something, or changing its meaning, needs ``/api/v2``.

It is made for a trusted program, not for a browser: with ``[auth]`` on, every
route needs the token, reads included. There is deliberately no list of jobs.
Whose job is whose is the caller's business.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

from flask import Blueprint, Response, jsonify, request

from factualexec.config import Config
from factualexec.deletion import delete_job
from factualexec.progress import progress, progress_dict
from factualexec.queue import RedisQueue
from factualexec.store import Event, Job, JobStore
from factualexec.submit import details_path, submit

API_VERSION = "1.2"
SCHEMA_FILE = Path(__file__).parent / "schema" / f"api-{API_VERSION}.json"

# What a caller may choose. The rest of ``Options`` is the operator's.
_CHOICES = ("mode", "selection", "details", "ai_review")


# What the log may tell outside. An error text can hold words of the narrative, and a file path
# says where it lies, so both stay in the store.
_TOLD = {
    "submitted": (),
    "status": ("status",),
    "stage": ("stage", "index", "total", "elapsed_ms"),
    "llm": ("step", "provider", "model", "outcome"),
    "deleted": (),
}


def _log(events: list[Event]) -> list[dict[str, Any]]:
    return [
        {"at": e.at, "kind": e.kind, **{name: e.data[name] for name in _TOLD[e.kind] if name in e.data}}
        for e in events if e.kind in _TOLD
    ]


def _error(status: int, code: str, message: str) -> tuple[Response, int]:
    return jsonify({"error": {"code": code, "message": message}}), status


def _public(store: JobStore, job: Job, workers: int) -> dict[str, Any]:
    """A job without file paths, internal metadata or error texts."""
    return {
        "job_id": job.job_id,
        "status": job.status,
        "created_at": job.created_at,
        "finished_at": job.finished_at,
        "progress": progress_dict(progress(store, job, store.events(job.job_id), workers)),
    }


def blueprint(
    config: Config, store: JobStore, queue: RedisQueue, authorized: Callable[[], bool]
) -> Blueprint:
    """The ``/api/v1`` routes, over the daemon's store and queue."""
    api = Blueprint("api_v1", __name__, url_prefix="/api/v1")
    reports_dir = Path(config.store.data_dir).expanduser() / "reports"

    @api.before_request
    def gate() -> Any:
        if not authorized():
            return _error(401, "unauthorized", "A valid token is required")
        return None

    @api.after_request
    def private(response: Response) -> Response:
        response.headers["Cache-Control"] = "no-store"
        return response

    @api.route("/health")
    def health() -> Any:
        return jsonify({"api_version": API_VERSION, "redis": queue.healthy(),
                        "queued": store.count_queued(),
                        "deletes_after_days": config.store.report_retention_days
                        if config.store.delete_automatically else None})

    @api.route("/jobs", methods=["POST"])
    def create() -> Any:
        from factualreport import Options
        from factualreport.checks import MAX_CHARACTERS, why_not

        data = request.get_json(silent=True)
        if not isinstance(data, dict) or not isinstance(data.get("text"), str):
            return _error(400, "bad_request", "Send a JSON object with a 'text'")
        unknown = sorted(set(data) - {"text", *_CHOICES})
        if unknown:
            return _error(400, "bad_request", f"Unknown field: {', '.join(unknown)}")
        options = {name: data[name] for name in _CHOICES if name in data}
        try:
            Options(**options)
        except (TypeError, ValueError, AttributeError) as e:
            return _error(400, "bad_option", str(e))
        reason = why_not(data["text"], MAX_CHARACTERS)
        if reason:
            return _error(422, *reason)
        job_id = submit(store, queue, config, data["text"], options, submitted_by="api")
        return jsonify({"job_id": job_id, "status": "queued"}), 202

    @api.route("/jobs/<job_id>")
    def show(job_id: str) -> Any:
        job = store.get_job(job_id)
        if job is None:
            return _error(404, "no_job", "There is no such job")
        return jsonify(_public(store, job, config.queue.workers))

    @api.route("/jobs/<job_id>", methods=["DELETE"])
    def delete(job_id: str) -> Any:
        """Delete the narrative, the report and the names. A job that has not ended is cancelled.

        The job and its log stay. Its report and text then answer 410. Twice is no error.
        """
        job = store.get_job(job_id)
        if job is None:
            return _error(404, "no_job", "There is no such job")
        delete_job(store, reports_dir, job)
        return show(job_id)

    @api.route("/jobs/<job_id>/events")
    def events(job_id: str) -> Any:
        """What happened to the job, in order. The log is never changed and outlives the report."""
        if store.get_job(job_id) is None:
            return _error(404, "no_job", "There is no such job")
        return jsonify({"events": _log(store.events(job_id))})

    @api.route("/jobs/<job_id>/text")
    def text(job_id: str) -> Any:
        """The narrative as it was submitted, names included. For its writer only."""
        job = store.get_job(job_id)
        if job is None:
            return _error(404, "no_job", "There is no such job")
        try:
            return jsonify({"text": Path(str(job.metadata["_payload_path"])).read_bytes().decode()})
        except (KeyError, FileNotFoundError):
            return _error(410, "gone", "The narrative was not kept, or it was deleted")

    def saved(job_id: str, path_of: Callable[[Job], Path | None], missing: str) -> Any:
        job = store.get_job(job_id)
        if job is None:
            return _error(404, "no_job", "There is no such job")
        if not job.terminal:
            return _error(409, "not_ready", "The job has not ended yet")
        path = path_of(job)
        if path is None:
            return _error(404, "no_report", "The job ended without a report")
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return _error(410, "gone", missing)
        # Reports made before this version hold the narrative's place on this computer
        if isinstance(data.get("metadata"), dict):
            data["metadata"] = {k: v for k, v in data["metadata"].items() if not k.startswith("_")}
        return jsonify(data)

    @api.route("/jobs/<job_id>/report")
    def report(job_id: str) -> Any:
        """The Engine's result, unchanged: see factualreport/schema."""
        return saved(job_id, lambda job: Path(job.report_path) if job.report_path else None,
                     "The report was deleted")

    @api.route("/jobs/<job_id>/details")
    def details(job_id: str) -> Any:
        """Who and what the labels of the report stand for. Never part of the report."""
        return saved(job_id, lambda job: details_path(reports_dir, job.job_id) if job.report_path else None,
                     "No details were kept, or they were deleted")

    return api
