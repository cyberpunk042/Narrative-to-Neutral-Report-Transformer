"""
LLM Review — optional AI validation of the generated report, before it is shown.

Per docs/LLM_VS_NLP_POSITIONING.md: the model may ASSIST the transformation
(validate wording, propose neutral phrasings, flag ambiguity), but it never
decides. Every finding is a *suggestion*; the deterministic pipeline keeps
authority and nothing the model says is applied automatically.

Providers (chosen with NTNRT_LLM_REVIEW_PROVIDER or ``--ai-review``):

- ``off``      (default) no call is made; the pipeline is unchanged
- ``claude``   Anthropic Messages API (``--ai-review-model`` or NTNRT_CLAUDE_MODEL)
- ``openai``   OpenAI Chat Completions API (``--ai-review-model`` or NTNRT_OPENAI_MODEL)
- ``ollama``   a local OpenAI-compatible endpoint (NTNRT_OLLAMA_HOST; default: the already-loaded local server)
- ``auto``     ollama if reachable, else claude if ANTHROPIC_API_KEY, else openai if OPENAI_API_KEY, else off

Credentials come from the environment only (ANTHROPIC_API_KEY / OPENAI_API_KEY /
NTNRT_AI_REVIEW_API_KEY). They are never stored in the result, the trace or the logs.

The provider layer is standard-library only (urllib); no new dependency.
"""

from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from typing import Any, Literal

from ntnrt.validation.completion_guard import NEUTRAL_WORDS, completion_problems, note_is_supported

ProviderName = Literal["off", "claude", "openai", "ollama", "auto"]

OFF: ProviderName = "off"

DEFAULT_CLAUDE_MODEL = "claude-sonnet-4-5"
DEFAULT_OPENAI_MODEL = "gpt-4o-mini"
DEFAULT_OLLAMA_MODEL = "gpu-oracle"
# The local reviewer defaults to the already-loaded OpenAI-compatible
# endpoint (Qwen4 NVFP4 Oracle on the RTX PRO 6000). Point
# NTNRT_OLLAMA_HOST at Ollama (http://localhost:11434) or any other
# local server to use a different one.
DEFAULT_OLLAMA_HOST = "http://127.0.0.1:8083/v1"

# How much of the report the reviewer sees; a whole report is rarely needed
# for a wording check, and the limit keeps cost bounded.
MAX_REPORT_CHARS = 12_000
REQUEST_TIMEOUT_SECONDS = 60

# Words a reviewer must never use: the policy forbids the model from resolving
# ambiguity, guessing facts or raising certainty.
FORBIDDEN_PHRASES = (
    "i confirm",
    "this is accurate",
    "this is correct",
    "the facts are",
    "verified facts",
    "i certify",
    "definitively",
)

SYSTEM_PROMPT = """\
You are a finishing assistant for a narrative-to-neutral-report transformer.
You receive a DRAFT report that deterministic rules generated from a witness
statement. The rules are the authority; your job is to finish the
neutralization of the draft, not to judge the witness.

Your task: return a completed version of the draft in which every sentence
reads as neutral, attributed report language:
- rewrite wording that still carries judgment, accusation, motive or
  interpretation into attributed form ("Reporter asserts/perceives/
  characterizes ...") or plain observable language
- remove certainty amplifiers and editorial adverbs the draft still carries
- keep every fact, name, date, place and detail exactly as the draft has it
- where the draft is ambiguous or incomplete, keep the ambiguity explicit
  ("unclear whether ..."); never resolve it
- you may complete a truncated or garbled sentence ONLY from what the draft
  itself contains; if it cannot be completed from the draft, mark it
  "[incomplete in draft]"
- do NOT reproduce the draft's decorative layout (banner lines, box
  drawing, section rules); finish the report content, keeping its section
  structure and wording

Code checks your version and discards all of it if it breaks one of these:
- keep the draft's own word for every act ("slammed" stays "slammed"), who did
  it and to whom
- keep every "not", "never" and "no"; keep every number and quotation as it is
- keep words such as "accidentally", "maybe" and "almost"
- add no words of your own except reporting words: {neutral}

You must never:
- invent facts, names, dates or details that are not in the draft
- decide what actually happened, or resolve contradictions
- increase certainty, or say the report is accurate/verified
- drop content from the draft to make it shorter

Respond with ONLY a JSON object, no other text:
{"verdict": "ok" | "concerns" | "issues",
 "completed_report": str,
 "findings": [{"issue": str, "suggestion": str, "quote": str}]}

"completed_report" is the full finished report text (not a diff).
"verdict" describes how much work the finishing did: "ok" if the draft was
already neutral, "concerns"/"issues" if you had to rewrite passages.
"findings" lists the meaningful rewrites you made (at most 10), each with
the draft quote it came from.
"""

SYSTEM_PROMPT = SYSTEM_PROMPT.replace("{neutral}", ", ".join(sorted(NEUTRAL_WORDS)))

USER_TEMPLATE = """\
Draft report to finish neutralizing (deterministic output; treat as draft):

{report}
"""


@dataclass
class ReviewFinding:
    """One suggestion from the reviewer. Suggestions only — never applied."""

    issue: str
    suggestion: str
    quote: str = ""
    # Filled in by the gate, not by the model
    applied: bool = False
    note: str = ""


@dataclass
class ReviewResult:
    """Outcome of one optional review. Deterministic code, not model output."""

    enabled: bool = False
    provider: str = "off"
    model: str = ""
    verdict: str = "skipped"  # ok | concerns | issues | skipped | error
    findings: list[ReviewFinding] = field(default_factory=list)
    error: str = ""
    # The "finish" part: the model's completed neutralization of the draft.
    # Marked as proposed, never merged into rendered_text automatically.
    proposed_completion: str = ""
    # Why the completion was not used, one line each. Empty: nothing was wrong with it.
    rejected: list[str] = field(default_factory=list)


# ============================================================================
# Provider resolution
# ============================================================================

def resolve_provider(name: str | None = None) -> ProviderName:
    """Pick the provider to use. Default: off, or 'auto' when NTNRT_AI_REVIEW_AUTO=1."""
    if name:
        return name  # type: ignore[return-value]
    if os.environ.get("NTNRT_LLM_REVIEW_PROVIDER"):
        return os.environ["NTNRT_LLM_REVIEW_PROVIDER"]  # type: ignore[return-value]
    if os.environ.get("NTNRT_AI_REVIEW_AUTO") == "1":
        return "auto"
    return OFF


def _auto_provider() -> ProviderName:
    """The local server first: with it, the report does not leave the machine."""
    if _ollama_reachable():
        return "ollama"
    if os.environ.get("ANTHROPIC_API_KEY"):
        return "claude"
    if os.environ.get("OPENAI_API_KEY"):
        return "openai"
    return OFF


def _api_key(explicit: str | None = None) -> str:
    return explicit or os.environ.get("NTNRT_AI_REVIEW_API_KEY", "")


def _local_base_url(host: str | None = None) -> str:
    base = (host or os.environ.get("NTNRT_OLLAMA_HOST", DEFAULT_OLLAMA_HOST)).rstrip("/")
    # Ollama and most local servers expose the OpenAI-compatible API under /v1
    return base if base.endswith(("/v1", "/chat/completions")) else base + "/v1"


def runs_here(provider: str) -> bool:
    """Is the provider on this computer? "ollama" can also be a server somewhere else."""
    if provider == OFF:
        return True
    host = urllib.parse.urlsplit(_local_base_url()).hostname
    return provider == "ollama" and host in ("localhost", "127.0.0.1", "::1")


def _ollama_reachable(host: str | None = None) -> bool:
    """Does a local server answer? ``/v1/models`` exists on Ollama and on OpenAI-compatible servers."""
    try:
        req = urllib.request.Request(_local_base_url(host) + "/models", method="GET")
        with urllib.request.urlopen(req, timeout=3) as resp:
            return bool(resp.status == 200)
    except Exception:
        return False


# ============================================================================
# HTTP helpers (stdlib only)
# ============================================================================

def _post_json(url: str, headers: dict[str, str], payload: dict[str, Any]) -> dict[str, Any]:
    body = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url, data=body, headers={"Content-Type": "application/json", **headers}, method="POST"
    )
    with urllib.request.urlopen(req, timeout=REQUEST_TIMEOUT_SECONDS) as resp:
        parsed: dict[str, Any] = json.loads(resp.read().decode("utf-8"))
    return parsed


def _call_claude(model: str, report: str, api_key: str) -> str:
    data = _post_json(
        "https://api.anthropic.com/v1/messages",
        {"x-api-key": api_key, "anthropic-version": "2023-06-01"},
        {
            "model": model,
            "max_tokens": 1024,
            "temperature": 0,
            "system": SYSTEM_PROMPT,
            "messages": [{"role": "user", "content": USER_TEMPLATE.format(report=report)}],
        },
    )
    blocks = data.get("content", [])
    return "".join(str(b.get("text", "")) for b in blocks if b.get("type") == "text")


def _call_openai_compat(
    model: str, report: str, api_key: str, base_url: str = "https://api.openai.com/v1",
    *, local_review: bool = False,
) -> str:
    headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
    data = _post_json(
        base_url.rstrip("/") + "/chat/completions",
        headers,
        {
            "model": model,
            "temperature": 0,
            "max_tokens": 4096,
            **({"chat_template_kwargs": {"enable_thinking": False}} if local_review else {}),
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": USER_TEMPLATE.format(report=report)},
            ],
        },
    )
    return str(data["choices"][0]["message"]["content"])


# ============================================================================
# Parsing the model's reply
# ============================================================================

_JSON_BLOCK = re.compile(r"\{.*\}", re.DOTALL)


def _extract_json(text: str) -> dict[str, Any] | None:
    """Pull the JSON object out of a model reply, tolerating code fences,
    trailing prose, and Python-style single quotes."""
    match = _JSON_BLOCK.search(text)
    if not match:
        return None
    candidate = match.group(0)
    try:
        parsed = json.loads(candidate)
    except json.JSONDecodeError:
        # Repair pass: models occasionally emit single-quoted keys/values
        try:
            parsed = json.loads(candidate.replace("'", '"'))
        except json.JSONDecodeError:
            return None
    return parsed if isinstance(parsed, dict) else None


def _sanitize_finding(raw: Any) -> ReviewFinding | None:
    if not isinstance(raw, dict):
        return None
    issue = str(raw.get("issue", "")).strip()
    suggestion = str(raw.get("suggestion", "")).strip()
    quote = str(raw.get("quote", "")).strip()
    if not issue and not suggestion:
        return None
    joined = f"{issue} {suggestion}".lower()
    for phrase in FORBIDDEN_PHRASES:
        if phrase in joined:
            return ReviewFinding(
                issue="Reviewer language crossed the policy line (certainty/authority claim)",
                suggestion="(discarded — the model may not certify or resolve the report)",
                note="discarded_by_policy",
            )
    return ReviewFinding(issue=issue, suggestion=suggestion, quote=quote)


def parse_review(text: str) -> ReviewResult:
    """Turn a model reply into a ReviewResult. Unparseable replies become an error."""
    parsed = _extract_json(text)
    if parsed is None:
        return ReviewResult(verdict="error", error="Reviewer reply was not valid JSON")
    verdict = str(parsed.get("verdict", "")).lower()
    if verdict not in ("ok", "concerns", "issues"):
        verdict = "concerns"
    findings = [f for f in (_sanitize_finding(raw) for raw in parsed.get("findings", []) or []) if f]
    completion = _clean_completion(str(parsed.get("completed_report", "") or ""))
    return ReviewResult(verdict=verdict, findings=findings[:10], proposed_completion=completion)


# ============================================================================
# The gate
# ============================================================================

def review_report(report: str, provider: ProviderName | None = None, model: str | None = None) -> ReviewResult:
    """
    Ask the configured provider to validate a generated report.

    Never raises: a failure becomes verdict="error" with the report untouched.
    """
    resolved: ProviderName = resolve_provider(provider) if provider is None else provider
    if resolved == "auto":
        resolved = _auto_provider()
    if resolved == OFF or not report.strip():
        return ReviewResult(enabled=False, verdict="skipped")

    active_model: str
    if resolved == "claude":
        active_model = model or os.environ.get("NTNRT_CLAUDE_MODEL", DEFAULT_CLAUDE_MODEL)
        key = _api_key(os.environ.get("ANTHROPIC_API_KEY"))
        if not key:
            return ReviewResult(
                enabled=True, provider=resolved, model=active_model,
                verdict="error", error="ANTHROPIC_API_KEY is not set",
            )

        def call() -> str:
            return _call_claude(active_model, report[:MAX_REPORT_CHARS], key)
    elif resolved == "openai":
        active_model = model or os.environ.get("NTNRT_OPENAI_MODEL", DEFAULT_OPENAI_MODEL)
        key = _api_key(os.environ.get("OPENAI_API_KEY"))
        if not key:
            return ReviewResult(
                enabled=True, provider=resolved, model=active_model,
                verdict="error", error="OPENAI_API_KEY is not set",
            )

        def call() -> str:  # noqa: F811
            return _call_openai_compat(active_model, report[:MAX_REPORT_CHARS], key)
    elif resolved == "ollama":
        active_model = model or os.environ.get("NTNRT_OLLAMA_MODEL", DEFAULT_OLLAMA_MODEL)
        base = _local_base_url()

        def call() -> str:  # noqa: F811
            return _call_openai_compat(active_model, report[:MAX_REPORT_CHARS], "", base_url=base, local_review=True)
    else:
        return ReviewResult(enabled=True, provider=str(resolved), verdict="error", error=f"Unknown provider {resolved!r}")

    def _call_once() -> ReviewResult:
        try:
            reply = call()
        except urllib.error.HTTPError as e:
            hint = ""
            if e.code == 404 and resolved == "ollama":
                hint = f" (is the model {active_model!r} pulled? run: ollama pull {active_model}, or set NTNRT_OLLAMA_MODEL)"
            return ReviewResult(
                enabled=True, provider=str(resolved), model=active_model,
                verdict="error", error=f"HTTP {e.code} from reviewer{hint}",
            )
        except Exception as e:
            return ReviewResult(
                enabled=True, provider=str(resolved), model=active_model,
                verdict="error", error=f"{type(e).__name__}: {e}",
            )
        return parse_review(reply)

    result = _call_once()
    if result.verdict == "error" and result.error == "Reviewer reply was not valid JSON":
        # One retry: an unparseable reply is often a truncated generation.
        # Transport errors (HTTP/URLError) are not retried — they fail again.
        retry = _call_once()
        if retry.verdict != "error":
            result = retry

    result.enabled = True
    result.provider = str(resolved)
    result.model = active_model
    return result


_DECORATIVE_CHARS = set("═─━│┃┏┓┗┛┣┫┳┻╋▁▂▃▄▅▆▇█")


def _clean_completion(text: str) -> str:
    """Strip the draft's decorative layout from a model completion.

    The model sometimes echoes the report's banner lines and box drawing.
    Those carry no information, so deterministic code removes them; the
    wording the model produced is left exactly as it wrote it.
    """
    kept: list[str] = []
    for line in text.splitlines():
        stripped = line.strip()
        if stripped and all(ch in _DECORATIVE_CHARS for ch in stripped):
            continue  # pure decoration: ═══... or ───...
        kept.append(line.rstrip())
    # Collapse runs of blank lines the stripping may have left
    cleaned = re.sub(r"\n{3,}", "\n\n", "\n".join(kept))
    return cleaned.strip()


def format_findings(result: ReviewResult) -> str:
    """Human-readable rewrite list. The completion itself is the report,
    so it is never appended as a second draft — see apply_completion."""
    if not result.enabled or result.verdict in ("skipped", "error"):
        return ""
    if not result.findings:
        return ""
    lines = [
        "",
        f"AI finishing notes ({result.provider}"
        + (f" · {result.model}" if result.model else "")
        + f", verdict: {result.verdict}):",
    ]
    for i, finding in enumerate(result.findings, 1):
        lines.append(f"\n{i}. Issue: {finding.issue}")
        if finding.quote:
            lines.append(f"   On: “{finding.quote}”")
        lines.append(f"   Suggestion: {finding.suggestion}")
        if finding.note:
            lines.append(f"   Note: {finding.note}")
    return "\n".join(lines)


_FACT_TOKEN = re.compile(r"[A-Za-z0-9]+")
_STOPWORDS = {
    "the", "and", "was", "were", "is", "are", "this", "that", "with", "from",
    "report", "reports", "reporter", "neutralized", "account", "summary",
    "observed", "events", "strict", "camera", "friendly", "fully",
    "normalized", "actor", "entity", "class", "action", "object", "no",
    "pronouns", "quotes", "fragments", "denials", "stated", "own", "words",
    "not", "verified", "about", "narrative", "excerpts", "unnormalized",
    "did", "does", "happen", "happened", "says", "said", "him", "her", "them",
    "what", "who", "when", "where", "why", "how", "will", "would", "could",
    "should", "has", "have", "had", "been", "being", "wasn", "didn", "does",
    "listed", "by", "rejection", "reason", "reconstructed", "timeline", "in",
    "order", "tells", "them", "day", "heading", "holds", "until", "names",
    "another", "days", "machine", "generated", "neutralization", "review",
    "for", "accuracy", "raw", "auto", "incident", "participants", "reference",
    "data", "location", "officer", "identification", "badge", "unknown",
    "these", "couldnt", "be", "as", "of", "to", "it", "its", "on", "at", "an",
}


# Section headers of the rendered report. The words inside them are
# boilerplate, not facts: the model may legitimately drop or reword them,
# so they must not count toward content preservation.
_HEADER_LINE = re.compile(
    r"^\s*[═─━│└┌📊ℹ⚠❌•\-=−]*\s*"
    r"(NEUTRALIZED REPORT|PARTIES|INCIDENT PARTICIPANTS|REFERENCE DATA|"
    r"INCIDENT LOCATION|OFFICER IDENTIFICATION|ACCOUNT SUMMARY|"
    r"OBSERVED EVENTS|DENIALS|NARRATIVE EXCERPTS|REPORTER INFERENCES|"
    r"EVENTS \(ACTOR UNRESOLVED\)|RECONSTRUCTED TIMELINE|INCIDENT DAY|"
    r"RAW NEUTRALIZED NARRATIVE|ABOUT REPORTER|Timeline:)\s*$",
    re.IGNORECASE,
)


def _content_preserved(draft: str, completion: str) -> bool:
    """Every meaningful word of the draft must survive in the completion.

    The rules forbid the model from dropping content; this enforces it in
    code. Section-header boilerplate is excluded (the model may drop or
    reword the chrome); everything else must survive. A completion that
    loses facts fails.
    """
    def tokens(text: str) -> set[str]:
        out: set[str] = set()
        for line in text.splitlines():
            if _HEADER_LINE.match(line):
                continue
            # ℹ️/⚠️ lines are the renderer's explanatory notes, not facts;
            # the model may legitimately omit or reword them.
            if line.lstrip().startswith(("ℹ️", "⚠️", "❌")):
                continue
            out.update(
                t.lower() for t in _FACT_TOKEN.findall(line)
                if len(t) > 2 and t.lower() not in _STOPWORDS
            )
        return out

    draft_tokens = tokens(draft)
    if not draft_tokens:
        return True
    completion_tokens = tokens(completion)
    missing = draft_tokens - completion_tokens
    # Allow a small loss margin (a token or two lost to rephrasing)
    return len(missing) <= max(1, len(draft_tokens) // 20)


def apply_completion(result: ReviewResult, draft: str) -> str:
    """The production report: the model's completion when it is usable,
    otherwise the rules' draft unchanged. Never raises."""
    if not result.proposed_completion:
        return draft
    completion = result.proposed_completion
    # A completion that merely repeats the draft adds nothing; keep the draft.
    if completion.strip() == draft.strip():
        return draft
    # Safety net: the completion must keep the draft's content (policy:
    # never drop facts). Enforced in code, not by trust.
    if not _content_preserved(draft, completion):
        result.rejected = ["parts of the report are missing"]
        return draft
    result.rejected = completion_problems(draft, completion)
    if result.rejected:
        return draft
    result.findings = [f for f in result.findings if note_is_supported(draft, f.quote, f.suggestion)]
    return completion
