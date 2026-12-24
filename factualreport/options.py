"""What the caller can choose for one report."""

from __future__ import annotations

from dataclasses import dataclass

from factualreport.adapters import Adapter, load_adapter
from ntnrt.pipelines import PIPELINE_VERSIONS, PROFILES
from ntnrt.policy.engine import DEFAULT_PROFILE

# Mode -> the NTNRT pipeline that makes it
MODES = {"report": "default", "structured": "structured_only", "raw": "raw"}
SELECTIONS = ("strict", "full", "timeline", "events", "recompose")
DETAILS = ("inline", "separate", "drop")
AI_REVIEW = ("off", "auto", "claude", "openai", "ollama")


@dataclass(frozen=True)
class Options:
    """
    The choices for one report. An unknown value is an error, never a silent default.

    Attributes:
        profile: Which rules to use: a built-in name, or an adapter from `load_adapter`.
        mode: ``report``, ``structured`` ("official document") or ``raw`` (basic neutralization).
        selection: Which events the report shows.
        details: What happens to names and identifying numbers. ``inline``: they stay in
            the report. ``separate``: the report has labels ("Officer 1"), and
            `Report.details` says who they are. ``drop``: labels only, nothing is kept.
        clean_report: True is short for ``details="drop"``. Always true if the report
            has labels, so also with ``separate``.
        rephrase: Smooth the wording with a small local model (needs the ``nlp`` extra).
            None leaves it to the NTNRT_USE_LLM environment variable.
        ai_review: Let a model finish the wording. All but ``off`` and ``ollama``
            can send the report over the internet.
        ai_review_model: Model name, if not the provider's default.
        pipeline_version: Which version of the pipelines makes the report.
            Today there is only "1". A version is not a package version: it
            names a whole set of pipelines that live side by side. See
            docs/future/MultiOutputMode.md.
    """

    profile: str | Adapter = DEFAULT_PROFILE
    mode: str = "report"
    selection: str = "strict"
    clean_report: bool = False
    details: str = "inline"
    rephrase: bool | None = None
    ai_review: str = "off"
    ai_review_model: str | None = None
    pipeline_version: str = "1"

    def __post_init__(self) -> None:
        for name, allowed in (
            ("profile", PROFILES),
            ("mode", tuple(MODES)),
            ("selection", SELECTIONS),
            ("ai_review", AI_REVIEW),
            ("details", DETAILS),
            ("pipeline_version", PIPELINE_VERSIONS),
        ):
            value = getattr(self, name)
            if value not in allowed and not (name == "profile" and isinstance(value, Adapter)):
                raise ValueError(f"Unknown {name} {value!r}. Choose one of: {', '.join(allowed)}")
        # The two always agree. In doubt, the names stay out
        if self.clean_report and self.details == "inline":
            object.__setattr__(self, "details", "drop")
        object.__setattr__(self, "clean_report", self.details != "inline")

    @property
    def adapter(self) -> Adapter:
        """The rules of this report. Built-in ones load the same way as all others."""
        return self.profile if isinstance(self.profile, Adapter) else load_adapter(self.profile)
