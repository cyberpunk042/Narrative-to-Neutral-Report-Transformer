"""What the caller can choose for one report."""

from __future__ import annotations

from dataclasses import dataclass

from ntnrt.pipelines import PROFILES
from ntnrt.policy.engine import DEFAULT_PROFILE

# Mode -> the NTNRT pipeline that makes it
MODES = {"report": "default", "structured": "structured_only", "raw": "raw"}
SELECTIONS = ("strict", "full", "timeline", "events", "recompose")
AI_REVIEW = ("off", "auto", "claude", "openai", "ollama")


@dataclass(frozen=True)
class Options:
    """
    The choices for one report. An unknown value is an error, never a silent default.

    Attributes:
        profile: Which rules to use.
        mode: ``report``, ``structured`` ("official document") or ``raw`` (basic neutralization).
        selection: Which events the report shows.
        clean_report: Leave out names and other identifiers.
        rephrase: Smooth the wording with a small local model (needs the ``nlp`` extra).
            None leaves it to the NTNRT_USE_LLM environment variable.
        ai_review: Let a model finish the wording. All but ``off`` and ``ollama``
            can send the report over the internet.
        ai_review_model: Model name, if not the provider's default.
    """

    profile: str = DEFAULT_PROFILE
    mode: str = "report"
    selection: str = "strict"
    clean_report: bool = False
    rephrase: bool | None = None
    ai_review: str = "off"
    ai_review_model: str | None = None

    def __post_init__(self) -> None:
        for name, allowed in (
            ("profile", PROFILES),
            ("mode", tuple(MODES)),
            ("selection", SELECTIONS),
            ("ai_review", AI_REVIEW),
        ):
            value = getattr(self, name)
            if value not in allowed:
                raise ValueError(f"Unknown {name} {value!r}. Choose one of: {', '.join(allowed)}")
