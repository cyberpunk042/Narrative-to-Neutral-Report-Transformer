"""Shared test fixtures.

NLP-model availability guard
----------------------------
The pipeline's NLP passes require spaCy's ``en_core_web_sm`` language model,
which is a separate data download (``python -m spacy download en_core_web_sm``). Without it, every test that exercises the
NLP engine raises ``OSError: [E050] Can't find model`` at ``spacy.load`` time.

Rather than let those surface as *failures*, we skip them when the model is
absent: a test that can't run its subject because an optional data dependency is
missing is a *skip*, not a failure. Tests that never touch the NLP engine are
unaffected — the guard only intercepts ``spacy.load``. Install the model and the
same tests run normally.

CI installs the model and sets ``NTNRT_REQUIRE_NLP_MODEL=1``, which turns a missing
model into an error so the NLP tests can never be skipped there unnoticed.
"""
from __future__ import annotations

import os

import pytest

SPACY_MODEL = "en_core_web_sm"


def _model_available() -> bool:
    try:
        import spacy
        spacy.load(SPACY_MODEL)
        return True
    except Exception:
        return False


_NLP_MODEL_AVAILABLE = _model_available()

if os.environ.get("NTNRT_REQUIRE_NLP_MODEL") == "1" and not _NLP_MODEL_AVAILABLE:
    raise RuntimeError(f"NTNRT_REQUIRE_NLP_MODEL=1 but spaCy model {SPACY_MODEL!r} cannot be loaded")


def pytest_addoption(parser):
    parser.addoption(
        "--update-golden",
        action="store_true",
        default=False,
        help="Rewrite the golden report-text file from the current engine",
    )


@pytest.fixture(autouse=True)
def _skip_when_spacy_model_missing(monkeypatch):
    """Turn "NLP model not installed" into a per-test skip at ``spacy.load``.

    ``pytest.skip`` raises ``Skipped`` (a ``BaseException`` subclass), so it
    propagates cleanly through the pipeline's ``except OSError`` / ``except
    Exception`` handlers and is recorded as a skip on whichever test reached the
    NLP engine — nothing else is affected."""
    if _NLP_MODEL_AVAILABLE:
        return
    try:
        import spacy
    except Exception:
        return  # spaCy itself unimportable — nothing to patch; leave collection as-is

    def _skip_load(*_args, **_kwargs):
        pytest.skip(
            f"spaCy model {SPACY_MODEL!r} not installed "
            f"(run `python -m spacy download {SPACY_MODEL}`)"
        )

    monkeypatch.setattr(spacy, "load", _skip_load)


@pytest.fixture(scope="session", autouse=True)
def _remember_parses():
    """Tests that call a single function parse outside a report, where nothing is remembered."""
    from ntnrt.nlp.spacy_loader import remember_parses

    with remember_parses():
        yield
