"""The FactualReport Engine: one way in, and imports that point one way only."""

import ast
import os
import subprocess
import sys
from pathlib import Path

import pytest

from factualreport import Engine, Options
from ntnrt.core import engine as core

ROOT = Path(__file__).parents[2]
TEXT = "Officer Smith brutally grabbed my arm."


@pytest.fixture(scope="module")
def engine():
    return Engine()


def test_one_call_makes_a_report(engine):
    report = engine.run(TEXT)
    assert report.status == "success"
    assert "grabbed" in report.text and "brutally" not in report.text.split("ORIGINAL WORDING")[0]
    assert report.content.rendered_text == report.text


def test_the_package_function_works_without_any_setup(monkeypatch):
    monkeypatch.setattr(core, "_engine", None)
    assert core.transform(TEXT).rendered_text == Engine().run(TEXT).text
    assert core.transform(TEXT, "nope").diagnostics[0].code == "PIPELINE_NOT_FOUND"


@pytest.mark.parametrize("wrong", [
    {"profile": "nope"}, {"mode": "nope"}, {"selection": "nope"}, {"ai_review": "nope"},
])
def test_an_unknown_choice_is_an_error(wrong):
    with pytest.raises(ValueError, match="Unknown .* 'nope'"):
        Options(**wrong)


def test_metadata_comes_back_and_never_steers_the_report(engine):
    sent = {"case": "A-17", "ai_review": "claude", "selection_mode": "full", "rephrase": True}
    report = engine.run(TEXT, metadata=sent)
    assert report.metadata == sent
    assert report.text == engine.run(TEXT).text
    assert not any(d.code.startswith("AI_") for d in report.diagnostics)


def test_a_clean_report_does_not_carry_the_name(engine):
    report = engine.run(TEXT, Options(clean_report=True))
    assert "Smith" not in report.source + report.text + report.content.model_dump_json()


def test_each_run_uses_its_own_profile(engine):
    text = "I went to the clinic the next day."
    expected = {p: Engine().run(text, Options(profile=p)).text for p in ("law_enforcement", "standard")}
    assert expected["law_enforcement"] != expected["standard"]
    for profile in ("standard", "law_enforcement", "standard"):
        assert engine.run(text, Options(profile=profile)).text == expected[profile]


def test_reports_made_at_the_same_moment_do_not_mix():
    """Between every two steps of one report, a report with other rules is made."""
    from ntnrt.core.context import TransformRequest
    from ntnrt.core.engine import Pipeline
    from ntnrt.pipelines import DEFAULT_PASSES

    text = "I went to the clinic the next day."
    profiles = ("law_enforcement", "standard")
    alone = {p: Engine().run(text, Options(profile=p)).text for p in profiles}
    for mine, other in (profiles, profiles[::-1]):
        seen = []

        def intrude(ctx, other=other, seen=seen):
            seen.append(Engine().run(text, Options(profile=other)).text)
            return ctx

        transformer = core.Engine()
        steps = [step for p in DEFAULT_PASSES for step in (intrude, p)]
        transformer.register_pipeline(Pipeline("mixed", "mixed", steps))
        result = transformer.transform(TransformRequest(text=text, profile=mine), "mixed")
        assert result.rendered_text == alone[mine]
        assert len(seen) == len(DEFAULT_PASSES) and set(seen) == {alone[other]}


def test_rephrase_belongs_to_the_request(engine, monkeypatch):
    from factualreport.ai import rephrase

    used = []
    monkeypatch.setattr(rephrase, "is_available", lambda: used.append(1))
    monkeypatch.setenv("NTNRT_USE_LLM", "1")
    engine.run(TEXT, Options(rephrase=False))
    assert not used
    engine.run(TEXT)
    assert len(used) == 1
    monkeypatch.delenv("NTNRT_USE_LLM")
    engine.run(TEXT, Options(rephrase=True))
    assert len(used) == 2


def test_a_new_start_of_the_program_gives_the_same_report():
    """Python shuffles sets differently in every process."""
    text = "They searched my car and found my phone, a jacket, a red folder, two old maps and a small lamp."
    code = f"from factualreport import Engine; print(ascii(Engine().run({text!r}).text))"
    reports = {
        subprocess.run(
            [sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True, check=True,
            env={**os.environ, "PYTHONHASHSEED": seed, "NTNRT_LOG_LEVEL": "silent"},
        ).stdout
        for seed in ("0", "1", "2")
    }
    assert len(reports) == 1
    assert "folder" in reports.pop()


def imported(path):
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            yield from (alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            yield node.module


def test_imports_point_one_way():
    """Platform -> Engine -> NTNRT. The ``ntnrt`` command is a user of the Engine, not a part of NTNRT."""
    cli = ROOT / "ntnrt" / "cli"
    layers = [
        ([p for p in (ROOT / "ntnrt").rglob("*.py") if cli not in p.parents], ("factualreport", "ntnrt.cli", "web")),
        (list((ROOT / "factualreport").rglob("*.py")), ("ntnrt.cli", "web")),
    ]
    for files, above in layers:
        assert files
        wrong = [
            f"{path.relative_to(ROOT)}: {name}" for path in files for name in imported(path)
            if any(name == layer or name.startswith(layer + ".") for layer in above)
        ]
        assert not wrong


def test_no_model_writes_inside_ntnrt():
    """SCOPE_AND_ETHICS.md §4. Models that write belong to factualreport/ai, after the rules' report."""
    writers = ("transformers", "torch", "urllib.request", "requests", "httpx", "anthropic", "openai")
    cli = ROOT / "ntnrt" / "cli"
    wrong = [
        f"{path.relative_to(ROOT)}: {name}"
        for path in (ROOT / "ntnrt").rglob("*.py") if cli not in path.parents
        for name in imported(path) if name.startswith(writers)
    ]
    assert not wrong
