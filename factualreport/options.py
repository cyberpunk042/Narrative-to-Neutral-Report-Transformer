"""What the caller can choose for one report."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from factualreport.adapters import Adapter, load_adapter
from ntnrt.nlp.clean_report import CHOICES, KINDS, NAMES_AND_NUMBERS
from ntnrt.pipelines import PIPELINE_VERSIONS, PROFILES
from ntnrt.policy.engine import DEFAULT_PROFILE

# Mode -> the NTNRT pipeline that makes it
MODES = {"report": "default", "structured": "structured_only", "raw": "raw"}
SELECTIONS = ("strict", "full", "timeline", "events", "recompose")
# What "separate" and "drop" take out of the report. The rest is easier to miss than to
# live without: a report without dates is hard to use
MOVED = ("person", "number", "organization", "place")
AI_REVIEW = ("off", "auto", "claude", "openai", "ollama")


@dataclass(frozen=True)
class Options:
    """
    The choices for one report. An unknown value is an error, never a silent default.

    Attributes:
        profile: Which rules to use: a built-in name, or an adapter from `load_adapter`.
        mode: ``report``, ``structured`` ("official document") or ``raw`` (basic neutralization).
        selection: Which events the report shows.
        details: What happens to people, numbers, organizations and places. ``inline``: they
            stay in the report. ``separate``: the report has labels ("Officer 1"), and
            `Report.details` says who they are. ``drop``: labels only, nothing is kept.
            Or a choice for each of `KINDS`: ``{"person": "separate", "date": "drop"}``, also
            written ``"person=separate,date=drop"``. What is not named stays in the report,
            and is listed in the details, if there are any.
        clean_report: True is short for ``details="person=drop,number=drop"``. Always true
            if the report has labels.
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
    details: str | Mapping[str, str] = "inline"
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
            ("pipeline_version", PIPELINE_VERSIONS),
        ):
            value = getattr(self, name)
            if value not in allowed and not (name == "profile" and isinstance(value, Adapter)):
                raise ValueError(f"Unknown {name} {value!r}. Choose one of: {', '.join(allowed)}")
        # The two always agree. In doubt, the names stay out
        details = self.details if isinstance(self.details, str) else ",".join(f"{k}={v}" for k, v in self.details.items()) or "inline"
        if self.clean_report and details == "inline":
            details = ",".join(f"{k}={v}" for k, v in NAMES_AND_NUMBERS.items())
        choices = _read_choices(details)
        if "=" in details:  # One way to write the same choice
            details = ",".join(f"{kind}={choices[kind]}" for kind in KINDS if f"{kind}=" in details)
        object.__setattr__(self, "details", details)
        object.__setattr__(self, "clean_report", set(choices.values()) != {"inline"})

    @property
    def detail_choices(self) -> dict[str, str]:
        """``inline``, ``separate`` or ``drop`` for each of `KINDS`."""
        return _read_choices(str(self.details))

    @property
    def keeps_details(self) -> bool:
        """Whether the report comes with details: something is separate, or the caller only wants a list."""
        choices = set(self.detail_choices.values())
        return "separate" in choices or ("=" in str(self.details) and choices == {"inline"})

    @property
    def adapter(self) -> Adapter:
        """The rules of this report. Built-in ones load the same way as all others."""
        return self.profile if isinstance(self.profile, Adapter) else load_adapter(self.profile)


def _read_choices(details: str) -> dict[str, str]:
    if details in CHOICES:
        return {kind: details if kind in MOVED else "inline" for kind in KINDS}
    choices = dict.fromkeys(KINDS, "inline")
    for part in details.split(","):
        kind, _, choice = (word.strip() for word in part.partition("="))
        if kind not in KINDS or choice not in CHOICES:
            raise ValueError(
                f"Unknown details {part.strip()!r}. Choose one of: {', '.join(CHOICES)}; "
                f"or one of them for each kind, such as person=separate. Kinds: {', '.join(KINDS)}"
            )
        choices[kind] = choice
    return choices
