"""Tests for the platform worker (SDD-001 B2).

The worker's bookkeeping — status transitions, event log, ack, failure
handling — is tested without a real Engine: ``run_job`` imports the Engine
lazily, so these tests point it at a stub via the module's engine cache. The
real Engine path is exercised by the integration test at the bottom, which is
skipped without the language model (the conftest guard).
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

import factualexec.worker as worker_mod
from factualexec.config import (
    AuthConfig,
    Config,
    LLMConfig,
    QueueConfig,
    StoreConfig,
    TelemetryConfig,
)
from factualexec.queue import QueuedJob
from factualexec.store import JobStore
from factualexec.worker import make_progress_writer, run_job


class FakeQueue:
    """Records what the worker asked the queue to do."""

    def __init__(self) -> None:
        self.acked: list[str] = []

    def acknowledge(self, *stream_ids: str) -> None:
        self.acked.extend(stream_ids)


class FakeReport:
    """Stands in for factualreport.Report."""

    def __init__(self, status: str = "success") -> None:
        self.result = type("R", (), {"status": type("S", (), {"value": status})()})()
        self.record = type("Rec", (), {"code": "sha256:code", "writing_models": []})()

    def to_json(self) -> str:
        return json.dumps({"fake": True})


@pytest.fixture()
def store(tmp_path: Path) -> JobStore:
    s = JobStore(tmp_path)
    yield s
    s.close()


@pytest.fixture()
def config(tmp_path: Path) -> Config:
    return Config(
        queue=QueueConfig(workers=1, redis_url="redis://unused", poll_ms=0),
        llm=LLMConfig(),
        store=StoreConfig(data_dir=str(tmp_path)),
        auth=AuthConfig(),
        telemetry=TelemetryConfig(),
    )


def _submit(store: JobStore, job_id: str = "job_1", text: str = "hello") -> QueuedJob:
    store.create_job(
        job_id=job_id,
        request_id=f"req_{job_id}",
        text_fingerprint="sha256:x",
        options={"mode": "report"},
        metadata={"_payload_path": ""},
    )
    return QueuedJob(job_id=job_id, stream_id="1-1")


def test_run_job_done(store: JobStore, config: Config, tmp_path: Path, monkeypatch) -> None:
    _submit(store)
    # Point the worker at a fake Engine and report.
    class FakeEngine:
        def run(self, text, options, metadata, request_id):  # noqa: ANN001, ARG002
            return FakeReport("success")

    monkeypatch.setitem(worker_mod._ENGINES, "w1", FakeEngine())
    q = FakeQueue()
    status = run_job(store, q, QueuedJob("job_1", "1-1"), "w1", config, tmp_path / "reports")
    assert status == "done"
    job = store.get_job("job_1")
    assert job is not None and job.status == "done"
    assert job.report_path is not None
    assert q.acked == ["1-1"]
    kinds = [e.kind for e in store.events("job_1")]
    assert "completed" in kinds


def test_run_job_refused(store: JobStore, config: Config, tmp_path: Path, monkeypatch) -> None:
    _submit(store)

    class FakeEngine:
        def run(self, text, options, metadata, request_id):  # noqa: ANN001, ARG002
            return FakeReport("refused")

    monkeypatch.setitem(worker_mod._ENGINES, "w1", FakeEngine())
    q = FakeQueue()
    status = run_job(store, q, QueuedJob("job_1", "1-1"), "w1", config, tmp_path / "reports")
    assert status == "refused"
    assert store.get_job("job_1").status == "refused"
    assert q.acked == ["1-1"]


def test_run_job_failure_is_recorded(store: JobStore, config: Config, tmp_path: Path, monkeypatch) -> None:
    _submit(store)

    class BrokenEngine:
        def run(self, text, options, metadata, request_id):  # noqa: ANN001, ARG002
            raise RuntimeError("boom")

    monkeypatch.setitem(worker_mod._ENGINES, "w1", BrokenEngine())
    q = FakeQueue()
    status = run_job(store, q, QueuedJob("job_1", "1-1"), "w1", config, tmp_path / "reports")
    assert status == "failed"
    job = store.get_job("job_1")
    assert job is not None and job.status == "failed"
    assert job.error is not None and "boom" in job.error
    # The queue entry is acked even on failure — the queue must keep moving.
    assert q.acked == ["1-1"]
    kinds = [e.kind for e in store.events("job_1")]
    assert "error" in kinds


@pytest.mark.parametrize("ends_with", ["a report", "an error"])
def test_job_cancelled_while_it_runs(
    store: JobStore, config: Config, tmp_path: Path, monkeypatch, ends_with: str
) -> None:
    """The cancellation counts, no report is left, and the worker takes the next job."""

    class CancelledEngine:
        def run(self, text, options, metadata, request_id):  # noqa: ANN001, ARG002
            if request_id == "req_job_1":
                store.cancel("job_1")
                if ends_with == "an error":
                    raise RuntimeError("boom")
            return FakeReport("success")

    monkeypatch.setitem(worker_mod._ENGINES, "w1", CancelledEngine())
    waiting = [_submit(store, "job_1"), _submit(store, "job_2")]
    q = FakeQueue()
    q.claim = lambda *a, **k: [waiting.pop(0)]  # type: ignore[attr-defined]
    reports = tmp_path / "reports"
    state = worker_mod.worker_loop(store, q, config, "w1", reports, running=lambda: bool(waiting))
    assert state.last_job == "job_2" and state.jobs_failed == 0
    assert store.get_job("job_1").status == "cancelled"
    assert store.get_job("job_2").status == "done"
    assert [p.name for p in reports.glob("*")] == ["job_2.json"]
    assert len(q.acked) == 2


def test_job_cancelled_while_its_report_is_written(
    store: JobStore, config: Config, tmp_path: Path, monkeypatch
) -> None:
    """The last moment: the report is on disk already, and is deleted again."""
    _submit(store)

    class LateReport(FakeReport):
        def to_json(self) -> str:
            store.cancel("job_1")
            return "{}"

    class FakeEngine:
        def run(self, text, options, metadata, request_id):  # noqa: ANN001, ARG002
            return LateReport("success")

    monkeypatch.setitem(worker_mod._ENGINES, "w1", FakeEngine())
    q = FakeQueue()
    status = run_job(store, q, QueuedJob("job_1", "1-1"), "w1", config, tmp_path / "reports")
    assert status == "cancelled" and store.get_job("job_1").status == "cancelled"
    assert not list((tmp_path / "reports").glob("*"))
    assert q.acked == ["1-1"]


def test_terminal_job_is_skipped(store: JobStore, config: Config, tmp_path: Path) -> None:
    _submit(store)
    store.set_status("job_1", "cancelled")
    q = FakeQueue()
    status = run_job(store, q, QueuedJob("job_1", "1-1"), "w1", config, tmp_path / "reports")
    assert status == "cancelled"
    assert q.acked == ["1-1"]  # acked so the entry does not loop


def test_missing_job_is_acked(store: JobStore, config: Config, tmp_path: Path) -> None:
    q = FakeQueue()
    status = run_job(store, q, QueuedJob("ghost", "1-1"), "w1", config, tmp_path / "reports")
    assert status == "failed"
    assert q.acked == ["1-1"]


def test_progress_writer_appends_stage_events(store: JobStore) -> None:
    _submit(store)
    hook = make_progress_writer(store, "job_1")
    hook("segment", 1, 3)
    hook("classify", 2, 3)
    stages = [e for e in store.events("job_1") if e.kind == "stage"]
    assert len(stages) == 2
    assert stages[0].data["stage"] == "segment"
    assert stages[1].data["index"] == 2
    assert stages[0].data["total"] == 3


# -- integration: the real Engine, skipped without the language model ----------------


def test_real_engine_end_to_end(store: JobStore, config: Config, tmp_path: Path) -> None:
    """One real report through run_job, with the progress hook recording stages."""
    spacy = pytest.importorskip("spacy")
    try:
        spacy.load("en_core_web_sm")
    except OSError:
        pytest.skip("en_core_web_sm not installed")

    # Put a real narrative where the worker will read it.
    payload = tmp_path / "payload.txt"
    payload.write_text("On Monday the clerk at the office lost my file.", encoding="utf-8")
    store.create_job(
        job_id="job_real",
        request_id="req_real",
        text_fingerprint="sha256:x",
        options={"mode": "report"},
        metadata={"_payload_path": str(payload)},
    )
    q = FakeQueue()
    status = run_job(store, q, QueuedJob("job_real", "1-1"), "w-real", config, tmp_path / "reports")
    assert status == "done"
    job = store.get_job("job_real")
    assert job is not None and job.status == "done"
    stages = [e for e in store.events("job_real") if e.kind == "stage"]
    assert len(stages) > 5  # the default pipeline has many passes
    assert q.acked == ["1-1"]


def test_llm_config_is_the_daemon_default_for_ai_review() -> None:
    """[llm] provider/model is the daemon default; an explicit request wins."""
    from factualexec.worker import _options_for

    # Config off: nothing is turned on.
    cfg_off = Config(
        queue=QueueConfig(workers=1, redis_url="redis://unused", poll_ms=0),
        llm=LLMConfig(provider="off"),
        store=StoreConfig(data_dir="~/.local/share/fr"),
        auth=AuthConfig(),
        telemetry=TelemetryConfig(),
    )
    assert _options_for({"mode": "report"}, cfg_off).ai_review == "off"

    # Config on: the daemon default turns the local reviewer on, with its model.
    cfg_on = Config(
        queue=QueueConfig(workers=1, redis_url="redis://unused", poll_ms=0),
        llm=LLMConfig(provider="ollama", model="gpu-logic"),
        store=StoreConfig(data_dir="~/.local/share/fr"),
        auth=AuthConfig(),
        telemetry=TelemetryConfig(),
    )
    options = _options_for({"mode": "report"}, cfg_on)
    assert options.ai_review == "ollama"
    assert options.ai_review_model == "gpu-logic"

    # An explicit request wins over the config.
    explicit = _options_for({"mode": "report", "ai_review": "off"}, cfg_on)
    assert explicit.ai_review == "off"


def test_the_claim_is_renewed_until_the_job_ends(monkeypatch) -> None:
    import time

    import factualexec.worker as w

    kept: list[tuple[str, str]] = []

    class Queue:
        def keep(self, consumer: str, stream_id: str) -> None:
            kept.append((consumer, stream_id))
            if len(kept) == 1:
                raise w.QueueError("Redis restarts")

    monkeypatch.setattr(w, "KEEP_EVERY_SECONDS", 0.01)
    with w._claim_kept(Queue(), "w1", w.QueuedJob(job_id="j", stream_id="1-0")):  # type: ignore[arg-type]
        time.sleep(0.2)
    count = len(kept)
    assert count > 1 and set(kept) == {("w1", "1-0")}
    time.sleep(0.05)
    assert len(kept) == count


def test_an_engine_error_is_failed_not_refused(store: JobStore, config: Config, tmp_path: Path, monkeypatch) -> None:
    """Refused means that the text was not suitable. Nobody may be told that when we failed."""
    _submit(store)
    report = FakeReport("error")
    report.result.diagnostics = [type("D", (), {
        "code": "CLEAN_REPORT_FAILED", "message": "near 'Hanson'", "level": type("L", (), {"value": "error"})(),
    })()]

    class FakeEngine:
        def run(self, text, options, metadata, request_id):  # noqa: ANN001, ARG002
            return report

    monkeypatch.setitem(worker_mod._ENGINES, "w1", FakeEngine())
    assert run_job(store, FakeQueue(), QueuedJob("job_1", "1-1"), "w1", config, tmp_path / "reports") == "failed"
    job = store.get_job("job_1")
    assert job is not None and job.error == "The Engine made no report: CLEAN_REPORT_FAILED"
