"""
FactualReport Engine: one way to make a neutral report from a program.

    from factualreport import Engine, Options

    report = Engine().run("Officer Smith grabbed my arm.", Options(clean_report=True))
    print(report.text)
    print(report.to_json())

It wraps NTNRT, which does the language work and knows nothing about this package.
See docs/milestones/engine_milestone.md.
"""

import logging

from factualreport.adapters import Adapter, load_adapter
from factualreport.analysis import DISCLAIMER, EngineRefusal
from factualreport.details import Details
from factualreport.engine import Engine
from factualreport.options import AI_REVIEW, MODES, SELECTIONS, Options
from factualreport.record import Record
from factualreport.report import Report
from factualreport.result import FORMAT_VERSION, Result
from ntnrt import __version__

__all__ = [
    "AI_REVIEW", "FORMAT_VERSION", "MODES", "SELECTIONS",
    "Adapter", "Details", "Engine", "Options", "Record", "Report", "Result", "load_adapter",
    "EngineRefusal", "DISCLAIMER",
    "__version__",
]

logging.getLogger(__name__).addHandler(logging.NullHandler())  # Silent unless the program wants a log
