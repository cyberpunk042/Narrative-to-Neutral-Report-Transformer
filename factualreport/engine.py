"""The entry point: text and options in, a report out."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from factualreport.ai import improve
from factualreport.checks import MAX_CHARACTERS, refusal, warn_if_unclear, why_not
from factualreport.options import MODES, Options
from factualreport.record import code_fingerprint, make_record
from factualreport.report import Report
from ntnrt.core.context import TransformRequest
from ntnrt.core.engine import Engine as Transformer
from ntnrt.nlp.spacy_loader import get_nlp
from ntnrt.pipelines import PIPELINES


class Engine:
    """
    Makes neutral reports. Reports can be made at the same moment, from several
    threads and with different options: nothing in a request is shared.

    Args:
        max_characters: Longer texts are refused. Time grows faster than length:
            5,000 characters take under a second, 80,000 about 14.

    Raises:
        RuntimeError: The language model is not installed. The message says how to get it.
    """

    def __init__(self, max_characters: int = MAX_CHARACTERS) -> None:
        self.max_characters = max_characters
        get_nlp()  # Now, not at the first report
        code_fingerprint()  # Now, so that a later edit of the files cannot count
        self._transformer = Transformer()
        for pipeline in PIPELINES.values():
            self._transformer.register_pipeline(pipeline)

    def run(
        self,
        text: str,
        options: Options | None = None,
        metadata: Mapping[str, Any] | None = None,
        request_id: str | None = None,
    ) -> Report:
        """
        Make one report.

        Args:
            text: The narrative.
            options: The choices for this report.
            metadata: The caller's own labels. They come back unchanged and are
                not checked for names, not even for a clean report.
            request_id: The caller's own name for this report. None: one is made.
                It goes into the record and into every log line of the report.

        Returns:
            The report. Its status is ``refused`` if the text is empty, too long or
            not in English; ``diagnostics`` says which.

        Raises:
            TypeError: ``text`` is not a string.
        """
        if not isinstance(text, str):
            raise TypeError(f"The narrative must be a str, not {type(text).__name__}")
        options = options or Options()

        if reason := why_not(text, self.max_characters):
            result = refusal(*reason)
        else:
            result = self._transformer.transform(
                TransformRequest(
                    text=text,
                    request_id=request_id,
                    metadata={"selection_mode": options.selection},
                    clean_report=options.clean_report,
                    profile=options.adapter.rules,
                ),
                MODES[options.mode],
            )
            warn_if_unclear(text, result)
        writing_models = improve(result, options)
        # A clean report must not carry the original narrative along
        source = (result.cleaned_input or "") if options.clean_report else text
        return Report(
            result=result,
            source=source,
            record=make_record(result, options, source, writing_models),
            metadata=dict(metadata or {}),
        )
