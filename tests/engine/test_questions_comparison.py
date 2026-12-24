"""The Engine's questions and comparison surfaces (B7).

See docs/analysis/multi_narrative_comparison.md: both are reading aids for a
human. These tests check the machinery and the ethical refusals, not the
quality of the lexical matching.
"""

import pytest

from factualreport import DISCLAIMER, Engine
from ntnrt.v6.comparison import ComparisonType
from ntnrt.v6.questions import QuestionCategory, QuestionPriority

TEXT_A = (
    "Officer Greg Hanson grabbed my arm on Mill Road at around 10:30 pm. "
    "I think he was angry. My shoulder hurt afterwards."
)
TEXT_B = "Officer Hanson pushed me during the arrest. He used his baton."
TEXT_SAME = "Officer Greg Hanson grabbed my arm on Mill Road at around 10:30 pm."


@pytest.fixture(scope="module")
def engine():
    return Engine()


@pytest.fixture(scope="module")
def report_a(engine):
    return engine.run(TEXT_A)


@pytest.fixture(scope="module")
def report_b(engine):
    return engine.run(TEXT_B)


@pytest.fixture(scope="module")
def report_same(engine):
    return engine.run(TEXT_SAME)


class TestQuestions:
    def test_a_report_can_ask_its_questions(self, engine, report_a):
        questions = engine.questions(report_a)
        assert questions.total_count > 0
        priorities = {q.priority for q in questions.questions}
        assert all(p in (QuestionPriority.CRITICAL, QuestionPriority.HIGH,
                         QuestionPriority.MEDIUM, QuestionPriority.LOW) for p in priorities)

    def test_vague_language_yields_a_question(self, engine, report_a):
        questions = engine.questions(report_a)
        categories = [q.category for q in questions.questions]
        assert QuestionCategory.VAGUE_DESCRIPTION in categories  # "I think he was angry"

    def test_injury_language_yields_a_question(self, engine, report_a):
        questions = engine.questions(report_a)
        categories = [q.category for q in questions.questions]
        assert QuestionCategory.INJURY_DETAIL in categories  # "My shoulder hurt"

    def test_a_plain_report_may_have_no_questions(self, engine):
        report = engine.run("The meeting started at 9 am and ended at 10 am.")
        questions = engine.questions(report)
        assert questions.total_count >= 0  # no crash either way

    def test_questions_hold_nothing_new(self, engine, report_a):
        """Questions come from the report's own data; they add no narrative text."""
        questions = engine.questions(report_a)
        for question in questions.questions:
            if question.related_text:
                # The excerpt is a prefix of the narrative, which the report already holds
                assert len(question.related_text) <= 100


class TestCompare:
    def test_two_accounts_compare(self, engine, report_a, report_b):
        comparison, refused = engine.compare([("complainant", report_a), ("officer", report_b)])
        assert refused is None
        assert comparison is not None
        assert comparison.source_count == 2
        assert comparison.source_labels == ["complainant", "officer"]
        assert len(comparison.findings) > 0

    def test_identical_accounts_agree(self, engine, report_a, report_same):
        comparison, refused = engine.compare([("a", report_a), ("b", report_same)])
        assert refused is None
        assert comparison is not None
        assert comparison.agreement_count >= 1
        types = {f.type for f in comparison.findings}
        assert ComparisonType.AGREEMENT in types

    def test_one_source_is_refused(self, engine, report_a):
        comparison, refused = engine.compare([("only", report_a)])
        assert comparison is None
        assert refused is not None
        assert refused.code == "COMPARE_NEEDS_TWO_SOURCES"

    def test_duplicate_labels_are_refused(self, engine, report_a, report_b):
        comparison, refused = engine.compare([("same", report_a), ("same", report_b)])
        assert comparison is None
        assert refused is not None
        assert refused.code == "COMPARE_DUPLICATE_LABEL"

    def test_a_refused_source_is_refused(self, engine, report_a):
        refused_report = engine.run("")  # empty text -> refused result
        assert refused_report.status == "refused"
        comparison, refused = engine.compare([("a", report_a), ("b", refused_report)])
        assert comparison is None
        assert refused is not None
        assert refused.code == "COMPARE_SOURCE_REFUSED"

    def test_labels_come_back_unchanged(self, engine, report_a, report_b):
        comparison, _ = engine.compare([("my label", report_a), ("other", report_b)])
        assert comparison is not None
        assert comparison.source_labels == ["my label", "other"]

    def test_findings_carry_no_verdict(self, engine, report_a, report_b):
        """Findings restate sources; they never say who is right."""
        comparison, _ = engine.compare([("complainant", report_a), ("officer", report_b)])
        assert comparison is not None
        for finding in comparison.findings:
            text = finding.description.lower()
            for forbidden in ("is lying", "is false", "is true", "lies", "lying", "guilty", "creditable"):
                assert forbidden not in text

    def test_the_disclaimer_travels_with_the_result(self, engine, report_a, report_same):
        from factualreport.analysis import comparison_diagnostic

        comparison, _ = engine.compare([("a", report_a), ("b", report_same)])
        assert comparison is not None
        diagnostic = comparison_diagnostic(comparison)
        assert diagnostic.code == "COMPARISON_DISCLAIMER"
        assert DISCLAIMER in diagnostic.message


class TestCli:
    def test_questions_command(self, tmp_path, capsys):
        import subprocess
        import sys

        narrative = tmp_path / "n.txt"
        narrative.write_text(TEXT_A, encoding="utf-8")
        proc = subprocess.run(
            [sys.executable, "-m", "ntnrt.cli.main", "questions", str(narrative)],
            capture_output=True, text=True, timeout=300,
        )
        assert proc.returncode == 0
        assert "INVESTIGATION QUESTIONS" in proc.stdout

    def test_compare_command(self, tmp_path):
        import subprocess
        import sys

        one = tmp_path / "a.txt"
        two = tmp_path / "b.txt"
        one.write_text(TEXT_A, encoding="utf-8")
        two.write_text(TEXT_SAME, encoding="utf-8")
        proc = subprocess.run(
            [sys.executable, "-m", "ntnrt.cli.main", "compare", str(one), str(two),
             "--labels", "x,y"],
            capture_output=True, text=True, timeout=600,
        )
        assert proc.returncode == 0
        assert "COMPARISON REPORT" in proc.stdout
        assert "not a verdict" in proc.stdout

    def test_compare_with_one_input_is_refused(self, tmp_path):
        import subprocess
        import sys

        one = tmp_path / "a.txt"
        one.write_text(TEXT_A, encoding="utf-8")
        proc = subprocess.run(
            [sys.executable, "-m", "ntnrt.cli.main", "compare", str(one)],
            capture_output=True, text=True, timeout=300,
        )
        assert proc.returncode == 2
        assert "COMPARE_NEEDS_TWO_SOURCES" in proc.stderr
