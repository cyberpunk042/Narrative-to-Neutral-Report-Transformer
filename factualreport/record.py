"""
How a report was made, so that somebody else can check or repeat it.

The record never says that a report is true. It holds no part of the narrative:
only a fingerprint of the text as processed, which for a clean report is the
text without the identifiers.
"""

from __future__ import annotations

import hashlib
from dataclasses import asdict, dataclass
from datetime import UTC
from functools import lru_cache
from importlib.metadata import version
from pathlib import Path
from typing import Any

import ntnrt
from factualreport.options import Options
from factualreport.result import FORMAT_VERSION, WritingModel
from ntnrt.ir.schema_v0_1 import TransformResult
from ntnrt.nlp.spacy_loader import get_nlp

ENGINE_VERSION = "0.1.0"

_CODE = (Path(__file__).parent, Path(ntnrt.__file__).parent)


@dataclass(frozen=True)
class Record:
    """
    How one report was made.

    Attributes:
        request_id: Different for every report.
        made_at: When, in UTC.
        versions: Engine, NTNRT, rules, result format and language model.
        code: Fingerprint of the program files, word lists included. Versions
            change rarely; this changes with every edit.
        rules: The profile and a fingerprint of its rules, as loaded.
        options: Every option, defaults included.
        input: Fingerprint of the text as processed. None if there is none.
        steps: The steps that ran to the end, in order.
        writing_models: Models that were asked to write, and what came of it.
            Empty: the rules alone wrote the report.
    """

    request_id: str
    made_at: str
    versions: dict[str, str]
    code: str
    rules: dict[str, str]
    options: dict[str, Any]
    input: str | None
    steps: list[str]
    writing_models: list[WritingModel]

    def as_dict(self) -> dict[str, Any]:
        """Plain data, ready for JSON."""
        return {**asdict(self), "writing_models": [m.model_dump() for m in self.writing_models]}


def fingerprint(data: bytes) -> str:
    """SHA-256, in full."""
    return f"sha256:{hashlib.sha256(data).hexdigest()}"


@lru_cache(maxsize=1)
def code_fingerprint() -> str:
    """One fingerprint for the program files: the same on Windows and Linux."""
    digest = hashlib.sha256()
    for package in _CODE:
        files = {p.relative_to(package.parent).as_posix(): p for p in package.rglob("*")
                 if p.suffix in {".py", ".yaml", ".txt"}}
        for name in sorted(files):
            content = files[name].read_bytes().replace(b"\r\n", b"\n")
            digest.update(f"{name}\0{len(content)}\0".encode() + content)
    return f"sha256:{digest.hexdigest()}"


def make_record(
    result: TransformResult, options: Options, source: str, writing_models: list[WritingModel]
) -> Record:
    """The record of a report that was just made."""
    adapter = options.adapter
    try:
        model = get_nlp().meta
        language_model = f"{model['lang']}_{model['name']} {model['version']}"
    except RuntimeError:  # Not installed. The report's diagnostics say so
        language_model = "not available"
    return Record(
        request_id=result.request_id,
        made_at=result.timestamp.astimezone(UTC).isoformat(),
        versions={
            "engine": ENGINE_VERSION,
            "ntnrt": ntnrt.__version__,
            "rules": adapter.version,
            "result_format": FORMAT_VERSION,
            "spacy": version("spacy"),
            "language_model": language_model,
        },
        code=code_fingerprint(),
        rules={"profile": adapter.name, "fingerprint": adapter.fingerprint},
        options={**asdict(options), "profile": adapter.name},
        input=fingerprint(source.encode()) if source else None,
        steps=result.steps,
        writing_models=writing_models,
    )
