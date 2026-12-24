"""
Rephrase: a small local model smooths the narrative, sentence by sentence.

The model sees what NTNRT found in a sentence, not the narrative. Its sentence is
used only if `guard.why_not` finds nothing wrong with it; otherwise the rules'
sentence stays.

Configuration:
- NTNRT_LLM_MODEL: Override the default model (default: google/flan-t5-small)
- NTNRT_LLM_DEVICE: Force device selection (cpu, cuda, auto)
"""

from __future__ import annotations

import logging
import os
from typing import Any

from factualreport.ai.guard import why_not
from ntnrt.ir.enums import EntityRole, SpanLabel
from ntnrt.ir.schema_v0_1 import Entity, Event, Segment, SemanticSpan, TransformResult
from ntnrt.render.verbatim import NARRATIVE_NOTE

logger = logging.getLogger(__name__)


# ============================================================================
# Model Configuration
# ============================================================================

def rephrasing_model() -> str:
    """
    Get the model name from configuration.

    Priority:
    1. NTNRT_LLM_MODEL environment variable
    2. Default fallback

    This enables users to:
    - Use a different HuggingFace model
    - Point to a local model path
    - Use custom fine-tuned models
    """
    return os.environ.get("NTNRT_LLM_MODEL", "google/flan-t5-small")


def _get_device_preference() -> str:
    """
    Get device preference from configuration.

    Options:
    - "auto": Use GPU if available, else CPU (default)
    - "cuda": Force GPU (fails if unavailable)
    - "cpu": Force CPU
    """
    return os.environ.get("NTNRT_LLM_DEVICE", "auto")


# Lazy-loaded model and tokenizer
_model = None
_tokenizer = None
_loaded_model_name: str | None = None


def _get_model() -> tuple[Any, Any]:
    """Lazy-load the model and tokenizer."""
    global _model, _tokenizer, _loaded_model_name

    model_name = rephrasing_model()

    # Reload if model name changed
    if _model is not None and _loaded_model_name == model_name:
        return _model, _tokenizer

    try:
        import torch
        from transformers import T5ForConditionalGeneration, T5Tokenizer

        logger.info(f"Loading LLM model: {model_name}")
        _tokenizer = T5Tokenizer.from_pretrained(model_name)
        _model = T5ForConditionalGeneration.from_pretrained(model_name)
        _loaded_model_name = model_name

        # Device selection
        device_pref = _get_device_preference()
        if device_pref == "cuda":
            if not torch.cuda.is_available():
                raise RuntimeError("NTNRT_LLM_DEVICE=cuda but CUDA not available")
            _model = _model.cuda()
            logger.info("Using GPU for LLM inference (forced)")
        elif device_pref == "auto" and torch.cuda.is_available():
            _model = _model.cuda()
            logger.info("Using GPU for LLM inference (auto-detected)")
        else:
            logger.info("Using CPU for LLM inference")

    except ImportError as e:
        raise RuntimeError(
            "LLM rendering requires transformers and torch. "
            "Install with: pip install transformers torch"
        ) from e

    return _model, _tokenizer


def is_available() -> bool:
    """Check if LLM rendering is available."""
    try:
        from transformers import T5ForConditionalGeneration  # noqa: F401  (availability probe)
        return True
    except ImportError:
        return False


def propose(segment: Segment, spans: list[SemanticSpan], entities: list[Entity], events: list[Event]) -> str:
    """The model's version of one sentence, unchecked."""
    model, tokenizer = _get_model()

    # Build structured prompt from IR (NOT from raw text)
    prompt = _build_ir_prompt(segment, spans, entities, events)

    # Generate with constrained settings
    import torch

    inputs = tokenizer(prompt, return_tensors="pt", max_length=512, truncation=True)
    if torch.cuda.is_available():
        inputs = {k: v.cuda() for k, v in inputs.items()}

    with torch.no_grad():
        outputs = model.generate(
            **inputs,
            max_new_tokens=150,
            do_sample=False,  # Deterministic
        )

    return str(tokenizer.decode(outputs[0], skip_special_tokens=True))


def _build_ir_prompt(
    segment: Segment,
    spans: list[SemanticSpan],
    entities: list[Entity],
    events: list[Event],
) -> str:
    """
    Build a structured prompt from IR components.

    The prompt describes WHAT to render, not HOW.
    The LLM's job is to produce fluent text from this structure.
    """
    lines = [
        "Rewrite the following observations into neutral, factual language.",
        "Preserve all details exactly. Do not add or infer anything.",
        "Use first-person perspective. Be concise.",
        "",
        "Observations:",
    ]

    # Add spans as structured observations
    for span in spans:
        if span.label in (SpanLabel.OBSERVATION, SpanLabel.ACTION, SpanLabel.STATEMENT):
            lines.append(f"- {span.text}")
        elif span.label == SpanLabel.TEMPORAL:
            lines.append(f"- Time: {span.text}")
        elif span.label == SpanLabel.SPATIAL:
            lines.append(f"- Location: {span.text}")
        elif span.label == SpanLabel.INTERPRETATION:
            lines.append(f"- Described as: {span.text}")

    # Add entities
    if entities:
        lines.append("")
        lines.append("Persons mentioned:")
        for entity in entities:
            role_desc = _role_description(entity.role)
            lines.append(f"- {role_desc}")

    # Add events
    if events:
        lines.append("")
        lines.append("Events:")
        for event in events:
            lines.append(f"- {event.description}")

    lines.append("")
    lines.append("Neutral rewrite:")

    return "\n".join(lines)


def _role_description(role: EntityRole) -> str:
    """Get a neutral description for an entity role."""
    descriptions = {
        EntityRole.REPORTER: "The narrator",
        EntityRole.SUBJECT: "Another person",
        EntityRole.AUTHORITY: "An authority figure",
        EntityRole.WITNESS: "A witness",
        EntityRole.INSTITUTION: "An organization",
        EntityRole.UNKNOWN: "A person",
    }
    return descriptions.get(role, "A person")


def rephrase(result: TransformResult) -> tuple[str, int, list[str]]:
    """
    Smooth the narrative of a finished report. The other sections stay as they are.

    Returns:
        The report, the number of sentences changed, and why others were refused

    Raises:
        Exception: Whatever the model raises. The report must then stay unchanged.
    """
    text = result.rendered_text or ""
    note = text.find(NARRATIVE_NOTE)
    at = note + len(NARRATIVE_NOTE) if note >= 0 else 0
    changed = 0
    refused: list[str] = []

    for segment in result.segments:
        sentence = (segment.neutral_text or segment.text).strip()
        start = text.find(sentence, at) if sentence else -1
        if start < 0:
            continue  # A later rule changed it: the report has the better version
        at = start + len(sentence)

        span_ids = {s.id for s in result.spans if s.segment_id == segment.id}
        proposal = propose(
            segment,
            [s for s in result.spans if s.id in span_ids],
            [e for e in result.entities if span_ids & set(e.mentions)],
            [e for e in result.events if span_ids & set(e.source_spans)],
        ).strip()
        if sentence.endswith(".") and proposal and proposal[-1] not in ".!?":
            proposal += "."
        if proposal == sentence:
            continue
        if problems := why_not(sentence, proposal):
            refused.append(problems[0])
            continue
        text = text[:start] + proposal + text[at:]
        at = start + len(proposal)
        changed += 1

    return text, changed, refused
