"""
NTNRT CLI — Command-line interface for transformations.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from factualreport import AI_REVIEW, SELECTIONS, Engine, Options
from ntnrt import __version__
from ntnrt.ir.schema_v0_1 import TransformResult
from ntnrt.ir.serialization import to_json
from ntnrt.pipelines import PIPELINES, PROFILES
from ntnrt.policy.engine import DEFAULT_PROFILE


def _use_utf8_output() -> None:
    """
    The report has lines and symbols that Windows' default encoding does not know.

    There, "ntnrt transform ... > report.txt" would stop with a UnicodeEncodeError.
    """
    for stream in (sys.stdout, sys.stderr):
        encoding = (getattr(stream, "encoding", None) or "utf-8").lower().replace("-", "")
        if encoding != "utf8" and hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")


def main() -> int:
    """Main CLI entry point."""
    _use_utf8_output()
    parser = argparse.ArgumentParser(
        prog="ntnrt",
        description="Narrative-to-Neutral Report Transformer",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"ntnrt {__version__}",
    )

    subparsers = parser.add_subparsers(dest="command", help="Commands")

    # Transform command
    transform_parser = subparsers.add_parser("transform", help="Transform a narrative")
    transform_parser.add_argument(
        "input",
        type=str,
        help="Input text or path to file (use - for stdin)",
    )
    transform_parser.add_argument(
        "-o",
        "--output",
        type=str,
        default=None,
        help="Output file path (default: stdout)",
    )
    transform_parser.add_argument(
        "--format",
        choices=["text", "result", "json", "ir", "structured"],
        default="text",
        help="Output format: text (default), result (JSON for other programs, stable format), "
        "structured, json, ir (internal data, can change at any time)",
    )
    transform_parser.add_argument(
        "--pipeline",
        choices=list(PIPELINES),
        default="default",
        help="Pipeline to use (default: default)",
    )
    transform_parser.add_argument(
        "--llm",
        action="store_true",
        help="Use LLM-based rendering (requires transformers, slower but more fluent)",
    )
    transform_parser.add_argument(
        "--ai-review",
        action="store_true",
        help="Let an AI model finish the report's wording (off by default). Its version replaces the rules' report if it keeps the facts",
    )
    transform_parser.add_argument(
        "--ai-review-provider",
        type=str,
        choices=[choice for choice in AI_REVIEW if choice != "off"],
        default=None,
        help="Reviewer provider: claude (Anthropic), openai (ChatGPT), ollama (local). Default: auto (local server if it answers, else claude, else openai)",
    )
    transform_parser.add_argument(
        "--ai-review-model",
        type=str,
        default=None,
        help="Reviewer model name (default: provider default, e.g. claude-sonnet-4-5 / gpt-4o-mini / llama3.1)",
    )
    transform_parser.add_argument(
        "--profile",
        type=str,
        default=DEFAULT_PROFILE,
        choices=PROFILES,
        help="Policy profile to use (default: law_enforcement)",
    )
    transform_parser.add_argument(
        "--raw",
        action="store_true",
        help="[DEBUG] Skip rendering, output raw decomposed IR. Shows what pipeline extracts before rewriting.",
    )
    transform_parser.add_argument(
        "--no-prose",
        action="store_true",
        help="Skip prose rendering, output structured data only (faster).",
    )
    transform_parser.add_argument(
        "--clean-report",
        action="store_true",
        help='Replace names, badge numbers and other identifiers with labels ("Officer 1", "[Badge 1]")',
    )
    transform_parser.add_argument(
        "--details",
        metavar="CHOICE",
        help="What happens to people, numbers, organizations and places: inline (they stay), separate (labels, and who "
        "they are in --details-file) or drop (labels only). Or per kind: person=separate,date=drop",
    )
    transform_parser.add_argument(
        "--details-file",
        metavar="FILE",
        help="Write who and what the labels stand for to FILE (alone: --details separate). Keep it apart from the report",
    )
    transform_parser.add_argument(
        "--mode",
        type=str,
        choices=SELECTIONS,
        default="strict",
        help="Selection mode: strict (default, camera-friendly only), full (all), timeline, events, recompose",
    )

    # Logging configuration
    transform_parser.add_argument(
        "--log-level",
        type=str,
        choices=["silent", "info", "verbose", "debug"],
        default=None,
        help="Log verbosity level (default: silent, or NTNRT_LOG_LEVEL env var; logs go to stderr)",
    )
    transform_parser.add_argument(
        "--log-channel",
        type=str,
        default=None,
        help="Comma-separated log channels to show (pipeline,transform,extract,policy,render,system). Default: all",
    )

    # Questions command: follow-up questions for one narrative
    questions_parser = subparsers.add_parser(
        "questions",
        help="Follow-up investigation questions for one narrative",
    )
    questions_parser.add_argument(
        "input",
        type=str,
        help="Input text or path to file (use - for stdin)",
    )
    questions_parser.add_argument(
        "--profile",
        type=str,
        default=DEFAULT_PROFILE,
        choices=PROFILES,
        help="Policy profile to use (default: law_enforcement)",
    )
    questions_parser.add_argument(
        "--format",
        choices=["text", "json"],
        default="text",
        help="Output format (default: text)",
    )

    # Compare command: side-by-side comparison of several accounts
    compare_parser = subparsers.add_parser(
        "compare",
        help="Compare several accounts of one incident (side by side, no verdict)",
    )
    compare_parser.add_argument(
        "inputs",
        type=str,
        nargs="+",
        help="Account files or texts, in order. Use --labels to name each one",
    )
    compare_parser.add_argument(
        "--labels",
        type=str,
        default=None,
        help="Comma-separated labels, one per input (default: source-1, source-2, ...)",
    )
    compare_parser.add_argument(
        "--profile",
        type=str,
        default=DEFAULT_PROFILE,
        choices=PROFILES,
        help="Policy profile to use (default: law_enforcement)",
    )
    compare_parser.add_argument(
        "--format",
        choices=["text", "json"],
        default="text",
        help="Output format (default: text)",
    )

    args = parser.parse_args()

    if args.command is None:
        parser.print_help()
        return 0

    if args.command == "transform":
        return run_transform(args)
    if args.command == "questions":
        return run_questions(args)
    if args.command == "compare":
        return run_compare(args)

    return 0


def run_transform(args: argparse.Namespace) -> int:
    """Run transformation command."""
    # Configure logging first
    from ntnrt.core.logging import configure_logging

    # Quiet by default: errors still reach the user as diagnostics in the output
    log_level = getattr(args, 'log_level', None) or os.environ.get("NTNRT_LOG_LEVEL", "silent")
    log_channel = getattr(args, 'log_channel', None)

    channels = None
    if log_channel:
        channels = [ch.strip() for ch in log_channel.split(",")]

    configure_logging(
        level=log_level,
        channels=channels,
        force=True,
    )

    # Get input text
    if args.input == "-":
        text = sys.stdin.read()
    elif len(args.input) < 256 and Path(args.input).exists():
        # Only check as path if it's short enough to be a valid path
        text = Path(args.input).read_text(encoding="utf-8")
    else:
        text = args.input

    if args.details_file and args.output and Path(args.details_file).resolve() == Path(args.output).resolve():
        print("ntnrt: --details-file and --output must be two files.", file=sys.stderr)
        return 1

    use_llm = args.llm and not args.raw and not args.no_prose
    if use_llm:
        from factualreport.ai.rephrase import is_available
        if not is_available():
            print("ntnrt: --llm needs the 'nlp' extra; using rule-based rendering.", file=sys.stderr)

    pipeline_id = "raw" if args.raw else "structured_only" if args.no_prose else args.pipeline
    ai_review = args.ai_review or args.ai_review_provider
    try:
        options = Options(
            profile=args.profile,
            mode={"default": "report", "structured_only": "structured"}.get(pipeline_id, pipeline_id),
            selection=args.mode,
            clean_report=args.clean_report,
            details=args.details or ("separate" if args.details_file and not args.clean_report else "inline"),
            # Without --llm, NTNRT_USE_LLM still decides
            rephrase=True if use_llm else None,
            ai_review=(args.ai_review_provider or "auto") if ai_review else "off",
            ai_review_model=args.ai_review_model,
        )
    except ValueError as wrong:
        print(f"ntnrt: {wrong}", file=sys.stderr)
        return 1
    if options.keeps_details and not args.details_file:
        print(f"ntnrt: --details {args.details} needs --details-file, or the names would be lost.", file=sys.stderr)
        return 1
    if args.details_file and not options.keeps_details:
        print("ntnrt: with these options there are no details to write to --details-file.", file=sys.stderr)
        return 1
    try:
        engine = Engine()
    except RuntimeError as missing:  # The language model
        print(f"ntnrt: {missing}", file=sys.stderr)
        return 1
    report = engine.run(text, options)
    result = report.result

    # Format output
    if args.format == "result":
        output = report.to_json()
    elif args.raw:
        # RAW mode: output decomposed structure without rewriting
        output = format_raw_output(result, report.source)
    elif args.no_prose or args.format == "structured":
        # Structured output (with or without prose)
        structured = report.content
        if args.no_prose:
            # Mark that prose was not rendered
            structured.rendered_text = "[prose rendering skipped - use without --no-prose for prose]"
        output = json.dumps(
            {**structured.model_dump(mode="json"), "record": report.record.as_dict()}, indent=2, ensure_ascii=False
        )
    elif args.format == "json":
        output = to_json(result)
    elif args.format == "ir":
        output = to_json(result, indent=4)
    else:
        output = result.rendered_text or ""
        if result.diagnostics:
            output += "\n\n--- Diagnostics ---\n"
            for diag in result.diagnostics:
                output += f"[{diag.level.value}] {diag.code}: {diag.message}\n"

    if report.details:
        Path(args.details_file).write_text(report.details.to_json() + "\n", encoding="utf-8")

    # Write output
    if args.output:
        Path(args.output).write_text(output, encoding="utf-8")
    else:
        print(output)

    return 0 if result.status.value in ("success", "partial") else 1


def format_raw_output(result: TransformResult, original_text: str) -> str:
    """
    Format raw pipeline output for debugging.

    Shows what the pipeline extracted WITHOUT any rewriting.
    This is the foundation for designing proper structured output.
    """
    lines = [
        "=" * 80,
        "NTNRT RAW OUTPUT (DEBUG MODE)",
        "=" * 80,
        "",
        "⚠️  DISCLAIMER: This is raw decomposition output.",
        "    No rewriting has been applied. This shows what NTNRT extracts",
        "    from the narrative BEFORE any neutralization.",
        "",
        "=" * 80,
        f"SEGMENTS ({len(result.segments)})",
        "=" * 80,
    ]

    for i, seg in enumerate(result.segments):
        contexts = ", ".join(seg.contexts) if seg.contexts else "(none)"
        lines.append(f"\n[{i}] {seg.id}")
        lines.append(f"    Text: {seg.text[:100]}{'...' if len(seg.text) > 100 else ''}")
        lines.append(f"    Contexts: {contexts}")
        lines.append(f"    Chars: {seg.start_char}-{seg.end_char}")

    # NEW: Atomic Statements section
    lines.append("")
    lines.append("=" * 80)
    lines.append(f"ATOMIC STATEMENTS ({len(result.atomic_statements)})")
    lines.append("=" * 80)

    for i, stmt in enumerate(result.atomic_statements[:30]):  # Limit to first 30
        stmt_type = stmt.type_hint.value if hasattr(stmt.type_hint, 'value') else str(stmt.type_hint)
        lines.append(f"\n[{i}] {stmt.id}")
        lines.append(f"    Type: {stmt_type} (confidence: {stmt.confidence:.2f})")
        lines.append(f"    Text: {stmt.text[:80]}{'...' if len(stmt.text) > 80 else ''}")
        lines.append(f"    Clause: {stmt.clause_type}")
        if stmt.connector:
            lines.append(f"    Connector: '{stmt.connector}'")
        if stmt.derived_from:
            lines.append(f"    Derived from: {stmt.derived_from}")
        if stmt.flags:
            lines.append(f"    Flags: {stmt.flags}")

    if len(result.atomic_statements) > 30:
        lines.append(f"\n  ... and {len(result.atomic_statements) - 30} more statements")

    lines.append("")
    lines.append("=" * 80)
    lines.append(f"POLICY DECISIONS ({len(result.policy_decisions)})")
    lines.append("=" * 80)

    for decision in result.policy_decisions[:50]:  # Limit to first 50
        action = decision.action.value if hasattr(decision.action, 'value') else str(decision.action)
        lines.append(f"\n  [{decision.rule_id}]")
        lines.append(f"    Action: {action}")
        lines.append(f"    Reason: {decision.reason}")
        if decision.affected_ids:
            lines.append(f"    Affects: {decision.affected_ids}")

    if len(result.policy_decisions) > 50:
        lines.append(f"\n  ... and {len(result.policy_decisions) - 50} more decisions")

    lines.append("")
    lines.append("=" * 80)
    lines.append(f"IDENTIFIERS ({len(result.identifiers)})")
    lines.append("=" * 80)

    for ident in result.identifiers[:20]:
        lines.append(f"  [{ident.type.value}] {ident.value}")

    if len(result.identifiers) > 20:
        lines.append(f"  ... and {len(result.identifiers) - 20} more")

    # Summary
    lines.append("")
    lines.append("=" * 80)
    lines.append("SUMMARY")
    lines.append("=" * 80)
    lines.append(f"  Segments: {len(result.segments)}")
    lines.append(f"  Atomic Statements: {len(result.atomic_statements)}")
    lines.append(f"  Spans: {len(result.spans)}")
    lines.append(f"  Policy decisions: {len(result.policy_decisions)}")
    lines.append(f"  Identifiers: {len(result.identifiers)}")
    lines.append(f"  Diagnostics: {len(result.diagnostics)}")
    lines.append("")
    lines.append("NOTE: In raw mode, no prose output is produced.")
    lines.append("      This is intentional - we're showing WHAT was extracted,")
    lines.append("      not HOW it would be rewritten.")

    return "\n".join(lines)


def _read_input(value: str) -> str:
    """Text from stdin ('-'), a file path, or the literal text itself."""
    if value == "-":
        return sys.stdin.read()
    if len(value) < 256 and Path(value).exists():
        return Path(value).read_text(encoding="utf-8")
    return value


def _quiet_logging() -> None:
    """Same quiet-by-default logging as transform."""
    from ntnrt.core.logging import configure_logging

    configure_logging(
        level=os.environ.get("NTNRT_LOG_LEVEL", "silent"),
        force=True,
    )


def run_questions(args: argparse.Namespace) -> int:
    """Follow-up questions for one narrative."""
    _quiet_logging()
    text = _read_input(args.input)
    try:
        engine = Engine()
    except RuntimeError as missing:  # The language model
        print(f"ntnrt: {missing}", file=sys.stderr)
        return 1
    report = engine.run(text, Options(profile=args.profile))
    if report.status not in ("success", "partial"):
        for diag in report.diagnostics:
            print(f"[{diag.level.value}] {diag.code}: {diag.message}", file=sys.stderr)
        return 1
    questions = engine.questions(report)
    if args.format == "json":
        print(questions.model_dump_json(indent=2))
        return 0
    if questions.total_count == 0:
        print("No follow-up questions: nothing in this report needs clarifying.")
        return 0
    icons = {"critical": "🔴", "high": "🟠", "medium": "🟡", "low": "⚪"}
    print(f"INVESTIGATION QUESTIONS ({questions.total_count})")
    print("Questions for a person to ask. They decide nothing and verify nothing.")
    print()
    for question in questions.questions:
        priority = question.priority.value if hasattr(question.priority, "value") else str(question.priority)
        category = question.category.value if hasattr(question.category, "value") else str(question.category)
        icon = icons.get(priority, "○")
        print(f"  {icon} [{priority.upper()}] {category.replace('_', ' ').title()}")
        print(f"     {question.text}")
        if question.related_text:
            excerpt = question.related_text[:80] + ("..." if len(question.related_text) > 80 else "")
            print(f"     Context: \"{excerpt}\"")
        if question.rationale:
            print(f"     Why: {question.rationale}")
        print()
    print(f"Summary: {questions.total_count} total"
          + (f", {questions.critical_count} critical" if questions.critical_count else "")
          + (f", {questions.high_count} high" if questions.high_count else ""))
    return 0


def run_compare(args: argparse.Namespace) -> int:
    """Side-by-side comparison of several accounts of one incident."""
    _quiet_logging()
    texts = [_read_input(value) for value in args.inputs]
    if args.labels:
        labels = [label.strip() for label in args.labels.split(",")]
        if len(labels) != len(texts):
            print(f"ntnrt: --labels has {len(labels)} labels for {len(texts)} inputs.", file=sys.stderr)
            return 2
    else:
        labels = [f"source-{i + 1}" for i in range(len(texts))]
    try:
        engine = Engine()
    except RuntimeError as missing:  # The language model
        print(f"ntnrt: {missing}", file=sys.stderr)
        return 1
    reports = [engine.run(text, Options(profile=args.profile)) for text in texts]
    sources = list(zip(labels, reports))
    comparison, refused = engine.compare(sources)
    if refused is not None:
        print(f"ntnrt: [{refused.code}] {refused.message}", file=sys.stderr)
        return 2
    assert comparison is not None  # narrowed above
    if args.format == "json":
        print(comparison.model_dump_json(indent=2))
        return 0
    from ntnrt.v6.comparison import format_comparison_report

    print(format_comparison_report(comparison))
    print()
    print("NOTE: This is a reading aid, not a verdict. Nothing here says which")
    print("account is true, ranks anyone, or has verified anything.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
