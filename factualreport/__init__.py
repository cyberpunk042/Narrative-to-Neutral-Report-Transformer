"""
FactualReport Engine: one way to make a neutral report from a program.

    from factualreport import Engine, Options

    report = Engine().run("Officer Smith grabbed my arm.", Options(clean_report=True))
    print(report.text)

It wraps NTNRT, which does the language work and knows nothing about this package.
See docs/milestones/engine_milestone.md.
"""

from factualreport.engine import Engine
from factualreport.options import AI_REVIEW, MODES, SELECTIONS, Options
from factualreport.record import ENGINE_VERSION, Record
from factualreport.report import Report

__all__ = ["AI_REVIEW", "MODES", "SELECTIONS", "Engine", "Options", "Record", "Report"]
__version__ = ENGINE_VERSION
