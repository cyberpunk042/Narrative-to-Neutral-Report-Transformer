import re

import pytest

from ntnrt.core.context import TransformRequest

pytestmark = pytest.mark.unit

INFLAMMATORY_TERMS = [
    "brutal", "vicious", "viciously", "thug", "pig", "scum",
    "obviously", "clearly", "undoubtedly", "intentionally", "deliberately", "ruthlessly",
]

def test_neutralization(engine, hard_cases):
    """
    Verify that inflammatory language is removed from the neutral narrative.

    Only the narrative section is checked: the other sections quote the
    reporter's own wording on purpose, labelled as such.
    """
    checked = 0
    failures = []
    for case in hard_cases:
        report = engine.transform(TransformRequest(text=case["input"])).rendered_text
        narrative = report.split("RAW NEUTRALIZED NARRATIVE", 1)[1]
        for term in INFLAMMATORY_TERMS:
            word = re.compile(rf"\b{term}\b", re.IGNORECASE)
            if word.search(case["input"]):
                checked += 1
                if word.search(narrative):
                    failures.append((case["id"], term, narrative.strip()[-200:]))

    assert checked > 0
    assert not failures
