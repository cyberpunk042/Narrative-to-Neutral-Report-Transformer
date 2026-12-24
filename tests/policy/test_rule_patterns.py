"""The engine skips a pattern it cannot compile, without a word. This test does not."""

import re
from pathlib import Path

import yaml

import ntnrt.policy

RULESETS = Path(ntnrt.policy.__file__).parent / "rulesets"

# Found by this test in the "law_enforcement" profile. They have never matched; repairing
# them changes which events are kept, so that needs its own review.
# 2026-12-24: both repaired (the inline (?i) flag was the break; the engine already
# compiles case-insensitively). The golden reports were compared before/after: identical.
KNOWN_BROKEN: set[str] = set()


def _broken_rules() -> dict[str, str]:
    broken = {}
    for path in RULESETS.rglob("*.yaml"):
        content = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        for rule in content.get("rules") or []:
            match = rule.get("match") or {}
            if match.get("type") != "regex":
                continue
            for pattern in match.get("patterns") or []:
                try:
                    re.compile(pattern)
                except re.error as error:
                    broken[rule["id"]] = str(error)
    return broken


def test_every_rule_pattern_compiles():
    broken = {rule: error for rule, error in _broken_rules().items() if rule not in KNOWN_BROKEN}
    assert broken == {}


def test_known_broken_rules_are_still_broken():
    """Take a repaired rule off the list."""
    assert KNOWN_BROKEN == _broken_rules().keys() & KNOWN_BROKEN
