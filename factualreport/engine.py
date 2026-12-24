"""The entry point: text and options in, a report out."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from factualreport.options import MODES, Options
from factualreport.report import Report
from ntnrt.core.context import TransformRequest
from ntnrt.core.engine import Engine as Transformer
from ntnrt.pipelines import PIPELINES
from ntnrt.policy.engine import get_default_profile, set_default_profile


class Engine:
    """
    Makes neutral reports. Create one and reuse it: the rules are then read once.

    Known limit until step 2 of the milestone: NTNRT holds the profile for the whole
    process, so do not make reports with *different* profiles at the same moment.
    """

    def __init__(self) -> None:
        self._transformer = Transformer()
        for pipeline in PIPELINES.values():
            self._transformer.register_pipeline(pipeline)

    def run(
        self,
        text: str,
        options: Options | None = None,
        metadata: Mapping[str, Any] | None = None,
    ) -> Report:
        """
        Make one report.

        Args:
            text: The narrative.
            options: The choices for this report.
            metadata: The caller's own labels. They come back unchanged and are
                not checked for names, not even for a clean report.
        """
        options = options or Options()
        if get_default_profile() != options.profile:
            set_default_profile(options.profile)

        internal: dict[str, Any] = {"selection_mode": options.selection}
        if options.rephrase is not None:
            internal["rephrase"] = options.rephrase
        if options.ai_review != "off":
            internal["ai_review"] = options.ai_review
            if options.ai_review_model:
                internal["ai_review_model"] = options.ai_review_model

        result = self._transformer.transform(
            TransformRequest(text=text, metadata=internal, clean_report=options.clean_report),
            MODES[options.mode],
        )
        # A clean report must not carry the original narrative along
        source = (result.cleaned_input or "") if options.clean_report else text
        return Report(result=result, source=source, metadata=dict(metadata or {}))
