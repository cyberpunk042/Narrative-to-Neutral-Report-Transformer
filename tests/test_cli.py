"""The commands documented in the README must work as written."""

import json

import pytest

from ntnrt.cli.main import main

pytestmark = pytest.mark.integration

TEXT = "Officer Smith brutally grabbed my arm."


def run(monkeypatch, capsys, *args):
    monkeypatch.setattr("sys.argv", ["ntnrt", "transform", *args])
    code = main()
    captured = capsys.readouterr()
    return code, captured.out, captured.err


@pytest.mark.parametrize("pipeline", ["default", "raw", "structured_only"])
def test_every_documented_pipeline_runs(monkeypatch, capsys, pipeline):
    code, out, _ = run(monkeypatch, capsys, TEXT, "--pipeline", pipeline)
    assert code == 0
    assert "Officer Smith grabbed my arm." in out


@pytest.mark.parametrize("fmt", ["json", "ir", "structured"])
def test_json_stdout_is_parseable_with_logging_on(monkeypatch, capsys, fmt):
    code, out, err = run(monkeypatch, capsys, TEXT, "--format", fmt, "--log-level", "info")
    assert code == 0
    json.loads(out)
    assert "pass_completed" in err


def test_quiet_by_default(monkeypatch, capsys):
    monkeypatch.delenv("NTNRT_LOG_LEVEL", raising=False)
    _, _, err = run(monkeypatch, capsys, TEXT)
    assert err == ""


def test_unknown_pipeline_is_rejected(monkeypatch, capsys):
    with pytest.raises(SystemExit):
        run(monkeypatch, capsys, TEXT, "--pipeline", "nope")
