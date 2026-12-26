"""
Engine — Pipeline orchestration.

The engine selects a pipeline, runs passes in order,
manages validation, and packages output.

The engine is NOT where domain logic lives.
"""

from __future__ import annotations

from collections.abc import Callable
from contextvars import ContextVar
from dataclasses import dataclass, replace

from ntnrt.core.context import TransformContext, TransformRequest
from ntnrt.ir.enums import TransformStatus
from ntnrt.ir.schema_v0_1 import TransformResult

# Type alias for a pass function
PassFn = Callable[[TransformContext], TransformContext]

# Type alias for a progress hook: one call per completed pass,
# (pass_name, index, total). The platform's workers set it; library callers
# never do, and a transform with no hook runs exactly as before.
ProgressFn = Callable[[str, int, int], None]

# The progress hook of the request being transformed, if any. Set per transform,
# never shared between requests on the same thread — the same discipline as the
# request-id logging context.
_progress: ContextVar[ProgressFn | None] = ContextVar("ntnrt_progress", default=None)


@dataclass
class Pipeline:
    """A named sequence of passes."""

    id: str
    name: str
    passes: list[PassFn]


class Engine:
    """
    Pipeline orchestrator.

    Runs passes in order, handles errors, and packages results.
    """

    def __init__(self) -> None:
        self._pipelines: dict[str, Pipeline] = {}
        # For requests that name no profile. None: the default one
        self.profile: str | None = None
        # Progress reporting for callers that watch (the platform). None: silent.
        self._progress_hook: ProgressFn | None = None

    def set_progress_hook(self, hook: ProgressFn | None) -> None:
        """Set the progress hook for transforms run from here on. None: no hook.

        The hook is called once per completed pass with ``(pass_name, index,
        total)``. It must not raise: a broken hook never breaks a report.
        """
        self._progress_hook = hook

    def register_pipeline(self, pipeline: Pipeline) -> None:
        """Register a pipeline by ID."""
        self._pipelines[pipeline.id] = pipeline

    def has_pipeline(self, pipeline_id: str) -> bool:
        """Is a pipeline with this ID registered?"""
        return pipeline_id in self._pipelines

    def transform(
        self,
        request: TransformRequest,
        pipeline_id: str | None = None,
    ) -> TransformResult:
        """
        Run a transformation.

        Args:
            request: The transformation request
            pipeline_id: Which pipeline to use (default: 'default')

        Returns:
            TransformResult with IR, trace, and diagnostics
        """
        from ntnrt.core.ids import numbered_ids
        from ntnrt.core.logging import bind_request_context, clear_request_context
        from ntnrt.nlp.spacy_loader import remember_parses

        request = replace(request, profile=request.profile or self.profile)
        # Every log line of this request carries its id, and nothing of it
        # leaks into the next request on the same thread.
        clear_request_context()
        bind_request_context(request_id=request.request_id)
        _progress.set(self._progress_hook)
        try:
            with remember_parses(), numbered_ids():
                return self._transform(request, pipeline_id)
        finally:
            clear_request_context()
            _progress.set(None)

    def _transform(self, request: TransformRequest, pipeline_id: str | None) -> TransformResult:
        if not request.clean_report and not request.keep_details:
            return self._run(request, pipeline_id)

        # Imported here: a plain transformation does not need it
        from ntnrt.nlp.clean_report import NAMES_AND_NUMBERS, clean_text
        try:
            clean = clean_text(
                request.text,
                request.detail_choices or (NAMES_AND_NUMBERS if request.clean_report else {}),
                keep_details=request.keep_details,
            )
            result = self._run(replace(request, text=clean.text, phones=clean.phones), pipeline_id)
            return clean.finish(result)
        except Exception as e:
            # Never fall back to a report with the names in it
            ctx = TransformContext.from_request(replace(request, text=""))
            ctx.status = TransformStatus.ERROR
            ctx.add_diagnostic(
                level="error",
                code="CLEAN_REPORT_FAILED",
                message=f"The clean report could not be made ({type(e).__name__}); nothing was produced",
                source="engine",
            )
            return ctx.to_result()

    def _run(self, request: TransformRequest, pipeline_id: str | None) -> TransformResult:
        pipeline_id = pipeline_id or "default"

        if pipeline_id not in self._pipelines:
            # Return error result
            ctx = TransformContext.from_request(request)
            ctx.status = TransformStatus.ERROR
            ctx.add_diagnostic(
                level="error",
                code="PIPELINE_NOT_FOUND",
                message=f"Pipeline '{pipeline_id}' not registered",
                source="engine",
            )
            return ctx.to_result()

        pipeline = self._pipelines[pipeline_id]
        ctx = TransformContext.from_request(request)

        # Initialize logging
        from ntnrt.core.logging import TransformLogger
        tlog = TransformLogger(request.request_id or "")

        # Run passes in order
        total = len(pipeline.passes)
        for index, pass_fn in enumerate(pipeline.passes, start=1):
            pass_name = pass_fn.__name__
            try:
                tlog.pass_start(pass_name)
                ctx = pass_fn(ctx)
                tlog.pass_end(pass_name)
                ctx.steps.append(pass_name)

                # Progress for watchers (the platform). A broken hook never
                # breaks the report: it is swallowed, and the pass already ran.
                hook = _progress.get()
                if hook is not None:
                    try:
                        hook(pass_name, index, total)
                    except Exception:
                        pass

                # Check for refusal
                if ctx.status == TransformStatus.REFUSED:
                    ctx.add_trace(
                        pass_name=pass_name,
                        action="pipeline_halted",
                    )
                    break

            except Exception as e:
                tlog.pass_error(pass_name, e)
                ctx.status = TransformStatus.ERROR
                ctx.add_diagnostic(
                    level="error",
                    code="PASS_ERROR",
                    message=f"Pass '{pass_name}' failed: {e}",
                    source="engine",
                )
                ctx.add_trace(
                    pass_name=pass_name,
                    action="error",
                )
                break

        # Log completion
        tlog.transform_complete(
            status=ctx.status.value,
            segments=len(ctx.segments),
            spans=len(ctx.spans),
            identifiers=len(ctx.identifiers),
            diagnostics=len(ctx.diagnostics),
        )

        return ctx.to_result()


# Global engine instance
_engine: Engine | None = None


def get_engine() -> Engine:
    """Get or create the global engine instance."""
    global _engine
    if _engine is None:
        _engine = Engine()
    return _engine


def transform(text: str, pipeline_id: str | None = None) -> TransformResult:
    """
    Convenience function for simple transformations.

    Args:
        text: Raw narrative text
        pipeline_id: Which pipeline to use

    Returns:
        TransformResult
    """
    from ntnrt.pipelines import PIPELINE_SETUPS  # It imports this module

    engine = get_engine()
    wanted = pipeline_id or "default"
    if not engine.has_pipeline(wanted) and wanted in PIPELINE_SETUPS:
        PIPELINE_SETUPS[wanted](engine)
    request = TransformRequest(text=text)
    return engine.transform(request, pipeline_id)
