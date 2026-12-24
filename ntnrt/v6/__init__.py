"""
NTNRT V6 - Verification Platform Features.

V6 introduces three major features:
1. Enhanced Timeline Reconstruction (timeline gaps, multi-day support)
2. Question Generation (automatic investigation questions)
3. Multi-Narrative Comparison (cross-reference multiple accounts)

Usage:
    from ntnrt.v6.questions import generate_all_questions, QuestionSet
    from ntnrt.v6.comparison import compare_narratives, ComparisonResult
"""

from ntnrt.v6.comparison import (
    ComparisonFinding,
    ComparisonResult,
    ComparisonType,
    SeverityLevel,
    compare_narratives,
    format_comparison_report,
)
from ntnrt.v6.questions import (
    InvestigationQuestion,
    QuestionCategory,
    QuestionPriority,
    QuestionSet,
    generate_all_questions,
)

__all__ = [
    # Questions
    "generate_all_questions",
    "QuestionSet",
    "InvestigationQuestion",
    "QuestionPriority",
    "QuestionCategory",
    # Comparison
    "compare_narratives",
    "format_comparison_report",
    "ComparisonResult",
    "ComparisonFinding",
    "ComparisonType",
    "SeverityLevel",
]
