"""
AI review gate: optional, suggestions-only, never breaks the report.

The provider calls are mocked; no test reaches the network. The real-machine
test with a live provider is manual (see docs/PROJECT_STRUCTURE_AND_DOMAIN_STYLE.md
and the --ai-review CLI flags).
"""

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from ntnrt.core.context import TransformRequest
from ntnrt.core.engine import Engine
from ntnrt.pipelines import setup_default_pipeline
from ntnrt.validation import llm_review as mod
from ntnrt.validation.llm_review import (
    ReviewFinding,
    ReviewResult,
    apply_completion,
    format_findings,
    parse_review,
    review_report,
)

# ============================================================================
# Parsing / policy
# ============================================================================

GOOD_REPLY = json.dumps(
    {
        "verdict": "concerns",
        "completed_report": "Reporter states that the officer took hold of their arm.",
        "findings": [
            {
                "issue": "Sentence reads as a judgment stated as fact.",
                "suggestion": "Reporter characterizes the stop as intimidating.",
                "quote": "The officer intimidated me.",
            }
        ],
    }
)


def test_parse_valid_json_reply():
    result = parse_review(GOOD_REPLY)
    assert result.verdict == "concerns"
    assert len(result.findings) == 1
    assert result.findings[0].quote == "The officer intimidated me."
    assert result.proposed_completion == "Reporter states that the officer took hold of their arm."


def test_parse_reply_without_completion():
    reply = json.dumps({"verdict": "ok", "findings": []})
    result = parse_review(reply)
    assert result.proposed_completion == ""


def test_parse_tolerates_code_fences():
    assert parse_review(f"```json\n{GOOD_REPLY}\n```").verdict == "concerns"


def test_parse_garbage_is_an_error_not_a_crash():
    result = parse_review("The report looks great to me!")
    assert result.verdict == "error"


def test_certainty_claims_are_discarded():
    reply = json.dumps(
        {
            "verdict": "ok",
            "findings": [{"issue": "I confirm this is accurate.", "suggestion": "None"}],
        }
    )
    result = parse_review(reply)
    assert len(result.findings) == 1
    assert result.findings[0].note == "discarded_by_policy"
    assert "certify" in result.findings[0].suggestion or "discarded" in result.findings[0].suggestion


def test_decoration_is_stripped_from_completion():
    reply = json.dumps({
        "verdict": "ok",
        "completed_report": "══════════\nNEUTRALIZED REPORT\n══════════\n\n\nOfficer 1 took hold of Reporter's arm.",
        "findings": [],
    })
    result = parse_review(reply)
    assert "═" not in result.proposed_completion
    assert "NEUTRALIZED REPORT" in result.proposed_completion
    assert "Officer 1 took hold of Reporter's arm." in result.proposed_completion


def test_single_quoted_json_is_repaired():
    reply = "{'verdict': 'ok', 'completed_report': 'Reporter states x.', 'findings': []}"
    result = parse_review(reply)
    assert result.verdict == "ok"
    assert result.proposed_completion == "Reporter states x."


def test_unparseable_reply_then_retry_succeeds(monkeypatch):
    calls = {"n": 0}
    replies = ["not json at all", GOOD_REPLY]

    def fake_call():
        text = replies[min(calls["n"], len(replies) - 1)]
        calls["n"] += 1
        return text

    monkeypatch.setattr(mod, "_call_openai_compat", lambda *a, **k: fake_call())
    monkeypatch.setattr(mod, "_call_claude", lambda *a, **k: fake_call())
    monkeypatch.setenv("ANTHROPIC_API_KEY", "***")
    result = review_report("some report", provider="claude")
    assert result.verdict == "concerns"
    assert calls["n"] == 2


def test_findings_are_capped():
    reply = json.dumps(
        {"verdict": "issues", "findings": [{"issue": f"i{n}", "suggestion": "s"} for n in range(30)]}
    )
    assert len(parse_review(reply).findings) == 10


def test_format_marks_suggestions_as_not_applied():
    result = ReviewResult(
        enabled=True,
        provider="claude",
        model="test-model",
        verdict="concerns",
        findings=[ReviewFinding(issue="x", suggestion="y")],
    )
    text = format_findings(result)
    assert "AI finishing notes" in text


def test_apply_completion_returns_the_completion():
    result = ReviewResult(
        enabled=True, provider="ollama", model="qwen2.5:14b", verdict="concerns",
        proposed_completion="Reporter states that Officer 1 took hold of their arm.",
    )
    assert apply_completion(result, "Officer 1 grabbed their arm.") == result.proposed_completion


# ============================================================================
# Provider selection / resolution (no network)
# ============================================================================

def test_off_by_default(monkeypatch):
    for var in ("NTNRT_AI_REVIEW_AUTO", "NTNRT_LLM_REVIEW_PROVIDER", "ANTHROPIC_API_KEY", "OPENAI_API_KEY"):
        monkeypatch.delenv(var, raising=False)
    result = review_report("some report")
    assert result.enabled is False
    assert result.verdict == "skipped"


def test_missing_key_is_an_error_not_a_crash(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    result = review_report("some report", provider="claude")
    assert result.enabled is True
    assert result.verdict == "error"
    assert "ANTHROPIC_API_KEY" in result.error


def test_auto_falls_back_to_off_without_anything(monkeypatch):
    for var in ("ANTHROPIC_API_KEY", "OPENAI_API_KEY"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setattr(mod, "_ollama_reachable", lambda host=None: False)
    assert mod._auto_provider() == "off"


@pytest.fixture
def local_server(monkeypatch):
    """An OpenAI-compatible server: it knows /v1/models, not Ollama's own /api/tags."""
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200 if self.path == "/v1/models" else 404)
            self.end_headers()

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setenv("no_proxy", "127.0.0.1")
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()
    server.server_close()


@pytest.mark.parametrize("suffix", ["", "/", "/v1", "/v1/"])
def test_auto_prefers_a_running_local_server(monkeypatch, local_server, suffix):
    monkeypatch.setenv("NTNRT_OLLAMA_HOST", local_server + suffix)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    assert mod._auto_provider() == "ollama"


def test_provider_can_be_set_in_the_environment(monkeypatch):
    monkeypatch.setenv("NTNRT_LLM_REVIEW_PROVIDER", "openai")
    assert mod.resolve_provider() == "openai"


def test_auto_picks_claude_when_key_present(monkeypatch):
    monkeypatch.setattr(mod, "_ollama_reachable", lambda host=None: False)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    assert mod._auto_provider() == "claude"


def test_unknown_provider_is_reported(monkeypatch):
    result = review_report("report", provider="gpt5-turbo")  # type: ignore[arg-type]
    assert result.verdict == "error"


# ============================================================================
# The gate pass — mocked provider, full engine run
# ============================================================================


@pytest.fixture
def engine():
    eng = Engine()
    setup_default_pipeline(eng)
    return eng


STORY = "Officer Greg Hanson grabbed my arm on Mill Road. I did not hit him."


def _fake_review(monkeypatch, result: ReviewResult):
    monkeypatch.setattr(mod, "review_report", lambda *a, **k: result)
    import ntnrt.passes.p76_llm_review as gate

    monkeypatch.setattr(gate, "review_report", lambda *a, **k: result)


def test_gate_is_off_unless_asked(engine, monkeypatch):
    def _boom(*a, **k):
        raise AssertionError("review must not run when not asked for")

    monkeypatch.setattr(mod, "review_report", _boom)
    import ntnrt.passes.p76_llm_review as gate

    monkeypatch.setattr(gate, "review_report", _boom)
    result = engine.transform(TransformRequest(text=STORY), "default")
    assert "AI REVIEW" not in (result.rendered_text or "")


def test_gate_makes_the_completion_the_production_report(engine, monkeypatch):
    # A realistic completion: long enough to pass the content-dropping guard,
    # but clearly different from the rules' draft.
    # Keeps every draft fact (grabbed, hit, Mill Road) — the guard enforces it
    finished_text = (
        "NEUTRALIZED REPORT\n\n"
        "Reporter states that Officer Greg Hanson grabbed Reporter's arm "
        "on Mill Road. Reporter denies that he hit anyone. "
        "This account was finished by an AI reviewer from the rules' draft."
    )
    findings_result = ReviewResult(
        enabled=True,
        provider="claude",
        model="test",
        verdict="concerns",
        proposed_completion=finished_text,
        findings=[ReviewFinding(issue="judgment wording", suggestion="attribute it", quote="grabbed")],
    )
    _fake_review(monkeypatch, findings_result)

    plain = engine.transform(TransformRequest(text=STORY), "default")
    reviewed = engine.transform(
        TransformRequest(text=STORY, metadata={"ai_review": "claude"}), "default"
    )

    # The shown report IS the finished one (plus the finishing notes) —
    # no second draft appended
    assert reviewed.rendered_text is not None
    assert reviewed.rendered_text.startswith(finished_text)
    assert "AI finishing notes" in reviewed.rendered_text
    # Provenance: the draft is preserved in the trace, the finisher is named
    assert any(t.action == "draft_replaced" for t in reviewed.trace)
    assert any(d.code == "AI_FINISH_APPLIED" for d in reviewed.diagnostics)
    assert "finished by" in next(d.message for d in reviewed.diagnostics if d.code == "AI_FINISH_APPLIED")
    # The un-reviewed run still shows the rules-only draft
    assert plain.rendered_text != reviewed.rendered_text


def test_gate_says_why_it_rejected_a_version(engine, monkeypatch):
    plain = engine.transform(TransformRequest(text=STORY), "default").rendered_text
    flipped = plain.replace("did not hit", "did hit")
    assert flipped != plain
    _fake_review(monkeypatch, ReviewResult(
        enabled=True, provider="claude", verdict="ok", proposed_completion=flipped,
        findings=[ReviewFinding(issue="x", suggestion="y")],
    ))
    reviewed = engine.transform(TransformRequest(text=STORY, metadata={"ai_review": "claude"}), "default")
    assert reviewed.rendered_text == plain
    [message] = [d.message for d in reviewed.diagnostics if d.code == "AI_FINISH_REJECTED"]
    assert "denial changed or missing" in message
    assert not any(d.code in {"AI_FINISH_APPLIED", "AI_FINISH_NO_CHANGE"} for d in reviewed.diagnostics)


def test_notes_with_new_facts_are_dropped():
    draft = "Officer Greg Hanson grabbed Reporter's arm."
    good = ReviewFinding(issue="wording", suggestion="attribute it", quote="grabbed Reporter's arm")
    result = ReviewResult(
        enabled=True, provider="claude", verdict="ok",
        proposed_completion="Reporter states that Officer Greg Hanson grabbed Reporter's arm.",
        findings=[
            good,
            ReviewFinding(issue="wording", suggestion="Reporter had a knife", quote=""),
            ReviewFinding(issue="wording", suggestion="attribute it", quote="punched Reporter"),
        ],
    )
    assert apply_completion(result, draft) == result.proposed_completion
    assert result.findings == [good]


def test_the_model_is_told_which_words_it_may_add():
    assert "{neutral}" not in mod.SYSTEM_PROMPT
    assert "characterize" in mod.SYSTEM_PROMPT


def test_gate_falls_back_to_the_draft_when_no_completion(engine, monkeypatch):
    _fake_review(monkeypatch, ReviewResult(enabled=True, provider="claude", verdict="ok", proposed_completion=""))
    plain = engine.transform(TransformRequest(text=STORY), "default")
    reviewed = engine.transform(
        TransformRequest(text=STORY, metadata={"ai_review": "claude"}), "default"
    )
    assert reviewed.rendered_text == plain.rendered_text
    assert any(d.code == "AI_FINISH_NO_CHANGE" for d in reviewed.diagnostics)


def test_completion_that_drops_content_is_rejected():
    draft = "Officer Greg Hanson grabbed the Reporter's arm badge 48213 on Mill Road at noon."
    result = ReviewResult(
        enabled=True, provider="claude", verdict="ok",
        proposed_completion="Officer Greg Hanson did something.",  # facts lost
    )
    assert apply_completion(result, draft) == draft


def test_header_boilerplate_may_be_dropped():
    from ntnrt.validation.llm_review import _content_preserved
    draft = (
        "═" * 40 + "\n"
        "NARRATIVE EXCERPTS (UNNORMALIZED)\n"
        "⚠️ These excerpts couldn't be normalized. Listed by rejection reason:\n"
        "  - Officer Greg Hanson grabbed Reporter's arm on Mill Road.\n"
    )
    completion = "Officer Greg Hanson grabbed Reporter's arm on Mill Road."
    assert _content_preserved(draft, completion)


def test_explanatory_note_lines_may_be_dropped():
    from ntnrt.validation.llm_review import _content_preserved
    draft = (
        "ℹ️ Reporter's own word is in quotation marks where the narrative "
        "does not settle who or what is meant.\n"
        "  • Officer Greg Hanson grabbed Reporter's arm on Mill Road.\n"
    )
    completion = "Officer Greg Hanson grabbed Reporter's arm on Mill Road."
    assert _content_preserved(draft, completion)


def test_completion_that_keeps_content_is_accepted():
    draft = "Officer Greg Hanson grabbed the Reporter's arm badge 48213 on Mill Road at noon."
    result = ReviewResult(
        enabled=True, provider="claude", verdict="ok",
        proposed_completion=(
            "Reporter states that Officer Greg Hanson took hold of the Reporter's arm, "
            "badge 48213, on Mill Road at noon."
        ),
    )
    assert apply_completion(result, draft) == result.proposed_completion


def test_identical_completion_keeps_the_draft():
    result = ReviewResult(enabled=True, provider="claude", verdict="ok", proposed_completion="same text")
    assert apply_completion(result, "same text") == "same text"


def test_gate_survives_a_provider_failure(engine, monkeypatch):
    _fake_review(
        monkeypatch,
        ReviewResult(enabled=True, provider="openai", verdict="error", error="HTTP 429 from reviewer"),
    )
    result = engine.transform(
        TransformRequest(text=STORY, metadata={"ai_review": "openai"}), "default"
    )
    assert result.status.value in ("success", "partial")
    assert any(d.code == "AI_FINISH_ERROR" for d in result.diagnostics)
    # The report itself is still there and clean
    assert result.rendered_text
    assert "AI REVIEW" not in result.rendered_text


def test_gate_never_leaks_a_key(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "***")
    # No key configured path: ensure the key never appears in any output text
    result = review_report("report", provider="claude")
    blob = result.__dict__.__str__() + format_findings(result)
    assert "super-secret" not in blob


def test_local_reviewer_uses_oracle_and_bounded_non_thinking_request(monkeypatch):
    from ntnrt.validation import llm_review as mod
    captured = {}
    def post(url, headers, payload):
        captured.update(url=url, payload=payload)
        return {"choices": [{"message": {"content": "{}"}}]}
    monkeypatch.setattr(mod, "_post_json", post)
    mod._call_openai_compat(mod.DEFAULT_OLLAMA_MODEL, "draft", "", mod.DEFAULT_OLLAMA_HOST, local_review=True)
    assert captured["url"] == "http://127.0.0.1:8083/v1/chat/completions"
    assert captured["payload"]["model"] == "gpu-oracle"
    assert captured["payload"]["max_tokens"] == 4096
    assert captured["payload"]["chat_template_kwargs"]["enable_thinking"] is False
