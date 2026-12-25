"""The entry point: text and options in, a report out."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from factualreport.ai import improve
from factualreport.analysis import (
    EngineRefusal,
    make_comparison,
    make_questions,
)
from factualreport.checks import MAX_CHARACTERS, refusal, warn_if_unclear, why_not
from factualreport.details import Details
from factualreport.options import MODES, Options
from factualreport.record import code_fingerprint, make_record
from factualreport.report import Report
from ntnrt.core.context import TransformRequest
from ntnrt.core.engine import Engine as Transformer
from ntnrt.nlp.spacy_loader import get_nlp
from ntnrt.pipelines import PIPELINES, pipeline_for
from ntnrt.v6.comparison import ComparisonResult
from ntnrt.v6.questions import QuestionSet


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

    def set_progress_hook(self, hook: Any | None) -> None:
        """Report each completed pipeline pass to `hook(pass_name, index, total)`.

        None: no reporting. The platform's workers set this so a watcher can
        draw the progress bar; library callers never touch it. A broken hook
        never breaks a report.
        """
        self._transformer.set_progress_hook(hook)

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
            # The pipeline the request's version owns. A version that does not
            # exist, or one that has no pipeline for this mode, is an error the
            # caller hears about — never a silent fall back to another version.
            try:
                pipeline = pipeline_for(options.pipeline_version, MODES[options.mode])
            except KeyError as missing:
                raise ValueError(str(missing).strip("'\"")) from missing
            self._transformer.register_pipeline(pipeline)
            result = self._transformer.transform(
                TransformRequest(
                    text=text,
                    request_id=request_id,
                    metadata={"selection_mode": options.selection},
                    clean_report=options.clean_report,
                    detail_choices=options.detail_choices,
                    keep_details=options.keeps_details,
                    profile=options.adapter.rules,
                ),
                pipeline.id,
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
            details=Details.from_result(result.request_id, result.details) if result.details else None,
        )

    def questions(self, report: Report) -> QuestionSet:
        """
        The follow-up questions of one report: timeline gaps, vague statements,
        actions without a known actor, injury and witness details.

        The questions hold nothing the report does not already hold. They are
        questions for a person to ask, not answers, and they decide nothing.
        """
        return make_questions(report.result)

    def compare(
        self,
        sources: list[tuple[str, Report]],
    ) -> tuple[ComparisonResult | None, EngineRefusal | None]:
        """
        Compare accounts of one incident, each under a caller-given label.

        Returns ``(comparison, None)`` on success, ``(None, refusal)`` when the
        request is refused: fewer than two sources, duplicate labels, or a
        source whose own report was refused.

        The comparison restates what the accounts say, side by side. It is not
        a verdict: it says nothing about which account is true, ranks no one,
        and verifies nothing. See docs/analysis/multi_narrative_comparison.md.
        """
        comparison, refused = make_comparison([(label, report.result) for label, report in sources])
        return comparison, refused
