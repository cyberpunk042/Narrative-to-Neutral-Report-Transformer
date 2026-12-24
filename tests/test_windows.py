"""Output must survive Windows' default encoding, cp1252. CI also runs on Windows itself."""

import os
import subprocess
import sys

import pytest

pytestmark = pytest.mark.integration


@pytest.mark.parametrize("pipeline", ["default", "raw"])
def test_redirected_report_is_utf8(pipeline):
    result = subprocess.run(
        [sys.executable, "-m", "ntnrt.cli.main", "transform", "He said “stop” to me.",
         "--pipeline", pipeline],
        capture_output=True,
        env={**os.environ, "PYTHONIOENCODING": "cp1252", "PYTHONUTF8": "0"},
    )
    assert result.returncode == 0, result.stderr.decode("utf-8", "replace")
    assert "NTNRT" in result.stdout.decode("utf-8") or "NEUTRAL" in result.stdout.decode("utf-8")


def test_server_starts_when_its_output_is_redirected():
    code = "import runpy; from flask import Flask; Flask.run = lambda *a, **k: None; " \
           "import web.server as s; s.subprocess.run = None; " \
           "runpy.run_module('web.server', run_name='__main__')"
    pytest.importorskip("flask")
    result = subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True,
        env={**os.environ, "PYTHONIOENCODING": "cp1252", "PYTHONUTF8": "0"},
    )
    assert result.returncode == 0, result.stderr.decode("utf-8", "replace")
    assert b"localhost:5050" in result.stdout
