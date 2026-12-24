"""
Domain adapters: the rules of one field, such as police or housing.

An adapter is one rules file. It supplies a name, a version, and rules that are added
to the standard ones:

    profile:
      id: housing
      version: "1.0"
      description: "Complaints between tenants and landlords"
    extends: standard
    rules:
      - id: housing_slumlord
        match: {type: keyword, patterns: ["slumlord"]}
        action: replace
        replacement: "landlord"

    report = engine.run(text, Options(profile=load_adapter("housing.yaml")))

It cannot leave out the standard rules, change the result format, skip the clean report
or turn on AI: there is no field for that. It is still trusted input. A rule can put any
words in place of others, so test it like code.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from ntnrt.policy.loader import get_ruleset


@dataclass(frozen=True)
class Adapter:
    """The rules of one field. Made by `load_adapter`."""

    name: str
    version: str
    description: str
    rules: str
    """What NTNRT loads: a built-in profile or the path of a file."""
    fingerprint: str
    """Changes whenever a rule does."""


def load_adapter(source: str | Path) -> Adapter:
    """
    Load an adapter. All its rules are checked now, not when the first report is made.

    Args:
        source: A built-in name (``law_enforcement``, ``standard``), or the path of a
            ``.yaml`` file. A file is read once per run of the program.

    Raises:
        FileNotFoundError: It does not exist
        ValueError: Something in it is wrong. The message says what
    """
    rules = str(source)
    if rules.endswith((".yaml", ".yml")):
        path = Path(source).resolve()
        if path.suffix != ".yaml":
            raise ValueError(f"{path}: the file name must end in .yaml")
        rules = str(path)
    ruleset = get_ruleset(rules)
    return Adapter(ruleset.id, ruleset.version, ruleset.description, rules, ruleset.fingerprint)
