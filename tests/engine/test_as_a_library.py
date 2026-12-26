"""What a program that uses the Engine may count on, before and beside the reports."""

import logging
import os
import subprocess
import sys
import threading
from pathlib import Path

import pytest

import factualreport
import ntnrt
from factualreport import Engine
from ntnrt.nlp import spacy_loader

ROOT = Path(__file__).parents[2]


def python(code: str, **env: str) -> subprocess.CompletedProcess[str]:
    clean = {k: v for k, v in os.environ.items() if not k.startswith("NTNRT_")}
    return subprocess.run(
        [sys.executable, "-X", "utf8", "-c", code], cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
        check=True, env={**clean, **env},
    )


def test_a_missing_language_model_stops_the_program_at_once(monkeypatch):
    def missing(name):
        raise OSError(f"Can't find model {name!r}")

    monkeypatch.setattr(spacy_loader, "_nlp", None)
    monkeypatch.setattr(spacy_loader, "_own", threading.local())
    monkeypatch.setattr(spacy_loader, "_load", missing)
    with pytest.raises(RuntimeError, match="python -m spacy download en_core_web_sm"):
        Engine()


def test_the_command_line_says_it_without_a_traceback(monkeypatch, capsys):
    from ntnrt.cli.main import main

    def missing(name):
        raise OSError

    monkeypatch.setattr(spacy_loader, "_nlp", None)
    monkeypatch.setattr(spacy_loader, "_own", threading.local())
    monkeypatch.setattr(spacy_loader, "_load", missing)
    monkeypatch.setattr(sys, "argv", ["ntnrt", "transform", "He left."])
    assert main() == 1
    assert "python -m spacy download en_core_web_sm" in capsys.readouterr().err


REPORT = "from factualreport import Engine; r = Engine().run('Maybe Officer Smith hit me.')"


@pytest.mark.integration
def test_silent_and_the_programs_own_log_is_left_alone():
    done = python(
        "import logging, structlog; logging.basicConfig(level=logging.DEBUG); before = logging.getLogger().handlers[:]\n"
        f"{REPORT}\n"
        "assert logging.getLogger().handlers == before and not structlog.is_configured()"
    )
    assert "ntnrt" not in done.stderr and done.stdout == ""


@pytest.mark.integration
def test_it_logs_when_asked():
    assert "pass_completed" in python(REPORT, NTNRT_LOG_LEVEL="info").stderr
    asked = "from ntnrt.core.logging import configure_logging; configure_logging('info')\n"
    assert "pass_completed" in python(asked + REPORT).stderr


def test_there_is_one_version():
    assert factualreport.__version__ == ntnrt.__version__
    assert f"## [{ntnrt.__version__}]" in (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    assert f"/v{ntnrt.__version__}/ntnrt-{ntnrt.__version__}-py3-none-any.whl" in (ROOT / "README.md").read_text(encoding="utf-8")


def test_loggers_have_a_handler_that_says_nothing():
    assert any(isinstance(h, logging.NullHandler) for h in logging.getLogger("factualreport").handlers)
