"""
FactualReport Engine: one way to make a neutral report from a program.

    from factualreport import Engine, Options

    report = Engine().run("Officer Smith grabbed my arm.", Options(clean_report=True))
    print(report.text)
    print(report.to_json())

It wraps NTNRT, which does the language work and knows nothing about this package.
See docs/milestones/engine_milestone.md.
"""

from factualreport.engine import Engine
from factualreport.options import AI_REVIEW, MODES, SELECTIONS, Options
from factualreport.record import ENGINE_VERSION, Record
from factualreport.report import Report
from factualreport.result import FORMAT_VERSION, Result

__all__ = [
    "AI_REVIEW", "FORMAT_VERSION", "MODES", "SELECTIONS", "Engine", "Options", "Record", "Report", "Result",
]
__version__ = ENGINE_VERSION
