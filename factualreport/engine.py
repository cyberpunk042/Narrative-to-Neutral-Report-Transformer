"""The entry point: text and options in, a report out."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from factualreport.options import MODES, Options
from factualreport.record import code_fingerprint, make_record
from factualreport.report import Report
from ntnrt.core.context import TransformRequest
from ntnrt.core.engine import Engine as Transformer
from ntnrt.pipelines import PIPELINES


class Engine:
    """
    Makes neutral reports. Reports can be made at the same moment, from several
    threads and with different options: nothing in a request is shared.
    """

    def __init__(self) -> None:
        code_fingerprint()  # Now, so that a later edit of the files cannot count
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

        internal: dict[str, Any] = {"selection_mode": options.selection}
        if options.rephrase is not None:
            internal["rephrase"] = options.rephrase
        if options.ai_review != "off":
            internal["ai_review"] = options.ai_review
            if options.ai_review_model:
                internal["ai_review_model"] = options.ai_review_model

        result = self._transformer.transform(
            TransformRequest(
                text=text,
                metadata=internal,
                clean_report=options.clean_report,
                profile=options.profile,
            ),
            MODES[options.mode],
        )
        # A clean report must not carry the original narrative along
        source = (result.cleaned_input or "") if options.clean_report else text
        return Report(
            result=result,
            source=source,
            record=make_record(result, options, source),
            metadata=dict(metadata or {}),
        )
