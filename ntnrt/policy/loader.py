"""
Policy Loader — Load and parse policy rulesets from YAML files.

Supports two modes:
1. Legacy: Load single YAML file (backwards compatible with base.yaml)
2. Profile: Load composed profile with includes from multiple category files
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import yaml

from ntnrt.policy.models import (
    ClassificationOutput,
    MatchType,
    PolicyRule,
    PolicyRuleset,
    PolicySettings,
    RuleAction,
    RuleCondition,
    RuleDiagnostic,
    RuleMatch,
    ValidationRule,
)

# Default ruleset directory
RULESETS_DIR = Path(__file__).parent / "rulesets"


def load_ruleset(name: str = "base") -> PolicyRuleset:
    """
    Load a policy ruleset by name.

    First checks for a profile in profiles/, then falls back to
    direct file loading for backwards compatibility.

    Special case: 'base' redirects to 'law_enforcement' profile
    as the default for backwards compatibility with v1.x.

    Args:
        name: Ruleset/profile name (without .yaml extension), or the path of a .yaml file

    Returns:
        Parsed PolicyRuleset

    Raises:
        FileNotFoundError: If ruleset file doesn't exist
        ValueError: If ruleset is invalid
    """
    # Backwards compatibility: 'base' now means 'law_enforcement' profile
    if name == "base":
        name = "law_enforcement"
    if name.endswith(".yaml"):
        return load_profile(name)

    # Check for profile first
    profile_path = RULESETS_DIR / "profiles" / f"{name}.yaml"
    if profile_path.exists():
        return load_profile(name)

    # Check for legacy/direct file
    path = RULESETS_DIR / f"{name}.yaml"
    if not path.exists():
        raise FileNotFoundError(f"Ruleset not found: {path}")

    with open(path, encoding="utf-8") as f:
        data = yaml.safe_load(f)

    return parse_ruleset(data)


def load_profile(name: str) -> PolicyRuleset:
    """
    Load a profile: the rules it extends, the files it includes, and its own rules.

    Args:
        name: A built-in profile, or the path of a ``.yaml`` file from outside the package

    Raises:
        FileNotFoundError: The profile or a file it includes does not exist
        ValueError: Something in it is wrong. Nothing is skipped silently
    """
    outside = name.endswith(".yaml")
    path = Path(name) if outside else RULESETS_DIR / "profiles" / f"{name}.yaml"
    if not path.is_file():
        raise FileNotFoundError(f"Profile not found: {path}")

    data = _read(path)
    info = data.get("profile") or {}
    settings = data.get("settings") or {}
    if outside:
        _check_outside(path, data, info)

    base = data.get("extends")
    rules: list[PolicyRule] = list(load_profile(base).rules) if base else []
    own: list[PolicyRule] = []
    for include in data.get("includes") or []:
        file = path.parent / include if include.startswith("./") else RULESETS_DIR / include
        own += _parse_rules(_read(file), file)
    own += _parse_rules(data, path)
    if outside:
        _check_outside_rules(path, own, {rule.id for rule in rules})
    rules += own

    for override in data.get("overrides") or []:
        _apply_override(rules, override)

    rules.sort(key=lambda r: r.priority, reverse=True)

    return PolicyRuleset(
        id=info.get("id", name),
        version=str(info.get("version", "2.0")),
        name=info.get("name", info.get("id", name)),
        description=info.get("description", ""),
        settings=PolicySettings(
            min_confidence=settings.get("min_confidence", 0.7),
            always_diagnose=settings.get("always_diagnose", True),
            allow_override=settings.get("allow_override", True),
        ),
        rules=rules,
        validation=[],
        extends=base,
    )


def built_in_profiles() -> list[str]:
    """The profiles that come with NTNRT."""
    return sorted(path.stem for path in (RULESETS_DIR / "profiles").glob("*.yaml"))


def _read(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise FileNotFoundError(f"Rules file not found: {path}")
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as error:
        raise ValueError(f"{path}: not valid YAML: {error}") from error
    if not isinstance(data, dict):
        raise ValueError(f"{path}: not a rules file")
    return data


def _parse_rules(data: dict[str, Any], path: Path) -> list[PolicyRule]:
    try:
        return [parse_rule(rule) for rule in data.get("rules") or []]
    except ValueError as error:
        raise ValueError(f"{path}: {error}") from error


def _check_outside(path: Path, data: dict[str, Any], info: dict[str, Any]) -> None:
    """Rules from outside add to the standard rules. They cannot leave them out or switch them off."""
    if unknown := set(data) - {"profile", "extends", "includes", "rules", "settings"}:
        raise ValueError(f"{path}: not allowed here: {', '.join(sorted(unknown))}")
    if not re.fullmatch(r"[a-z][a-z0-9_]*", str(info.get("id", ""))):
        raise ValueError(f"{path}: profile.id must be a name such as 'housing'")
    if info["id"] in {*built_in_profiles(), "base"}:
        raise ValueError(f"{path}: the name '{info['id']}' is taken by a built-in profile")
    if not info.get("version"):
        raise ValueError(f"{path}: profile.version is missing")
    if data.get("extends") not in built_in_profiles():
        raise ValueError(f"{path}: 'extends' must be one of: {', '.join(built_in_profiles())}")


def _check_outside_rules(path: Path, rules: list[PolicyRule], taken: set[str]) -> None:
    for rule in rules:
        if rule.id in taken:
            raise ValueError(f"{path}: the rule id '{rule.id}' is used twice")
        taken.add(rule.id)
        if rule.match.type is MatchType.REGEX:
            for pattern in rule.match.patterns:
                try:
                    re.compile(pattern)
                except re.error as error:
                    raise ValueError(f"{path}: rule '{rule.id}': pattern {pattern!r}: {error}") from error


def _apply_override(rules: list[PolicyRule], override: dict[str, Any]) -> None:
    """Apply an override to a rule in the list."""
    rule_id = override.get("id")
    for rule in rules:
        if rule.id == rule_id:
            if "enabled" in override:
                rule.enabled = override["enabled"]
            if "priority" in override:
                rule.priority = override["priority"]
            break


def parse_ruleset(data: dict[str, Any]) -> PolicyRuleset:
    """Parse ruleset from dictionary (legacy format)."""
    # Parse settings
    settings_data = data.get("settings", {})
    settings = PolicySettings(
        min_confidence=settings_data.get("min_confidence", 0.7),
        always_diagnose=settings_data.get("always_diagnose", True),
        allow_override=settings_data.get("allow_override", True),
    )

    # Parse rules
    rules = []
    for rule_data in data.get("rules", []):
        rules.append(parse_rule(rule_data))

    # Parse validation rules
    validation = []
    for val_data in data.get("validation", []):
        validation.append(ValidationRule(
            id=val_data["id"],
            description=val_data["description"],
            type=val_data["type"],
            terms=val_data.get("terms", []),
        ))

    return PolicyRuleset(
        version=data.get("version", "1.0"),
        name=data.get("name", "unnamed"),
        description=data.get("description", ""),
        settings=settings,
        rules=rules,
        validation=validation,
    )


def parse_rule(data: dict[str, Any]) -> PolicyRule:
    """
    Parse a single rule from dictionary.

    Raises:
        ValueError: The rule is not complete or not valid
    """
    try:
        # Parse match config
        match_data = data["match"]
        match = RuleMatch(
            type=MatchType(match_data["type"]),
            patterns=match_data["patterns"],
            context=match_data.get("context", []),
            case_sensitive=match_data.get("case_sensitive", False),
            exempt_following=match_data.get("exempt_following", []),
        )

        # Parse diagnostic if present
        diagnostic = None
        if "diagnostic" in data:
            diag_data = data["diagnostic"]
            diagnostic = RuleDiagnostic(
                level=diag_data["level"],
                code=diag_data["code"],
                message=diag_data["message"],
            )

        # Parse condition if present
        condition = None
        if "condition" in data:
            cond_data = data["condition"]
            condition = RuleCondition(
                context_includes=cond_data.get("context_includes", []),
                context_excludes=cond_data.get("context_excludes", []),
                span_label=cond_data.get("span_label"),
                segment_pattern=cond_data.get("segment_pattern"),
            )

        # V7 / Stage 1: Parse classification if present
        classification = None
        if "classification" in data:
            class_data = data["classification"]
            classification = ClassificationOutput(
                field=class_data.get("field", "is_camera_friendly"),
                value=class_data.get("value"),
                reason=class_data.get("reason"),
                confidence=class_data.get("confidence", 0.9),
            )

        rule = PolicyRule(
            id=data["id"],
            category=data.get("category", "uncategorized"),
            priority=data.get("priority", 50),
            description=data.get("description", ""),
            match=match,
            action=RuleAction(data["action"]),
            replacement=data.get("replacement"),
            reframe_template=data.get("reframe_template"),
            keep_original=data.get("keep_original", False),
            claim=data.get("claim", False),
            offence=data.get("offence", False),
            diagnostic=diagnostic,
            condition=condition,
            classification=classification,
            enabled=data.get("enabled", True),
            # V7 / Stage 4: Composition and domain support
            domain=data.get("domain"),
            tags=data.get("tags", []),
            extends=data.get("extends"),
        )
        if not isinstance(match.patterns, list):
            raise ValueError("'patterns' must be a list")
        return rule
    except (AttributeError, KeyError, TypeError, ValueError) as error:
        name = data.get("id", "without id") if isinstance(data, dict) else repr(data)
        problem = f"{error} is missing" if isinstance(error, KeyError) else error
        raise ValueError(f"rule '{name}': {problem}") from error


# Cache for loaded rulesets
_cache: dict[str, PolicyRuleset] = {}


def get_ruleset(name: str = "base", use_cache: bool = True) -> PolicyRuleset:
    """Get a ruleset, using cache by default."""
    if use_cache and name in _cache:
        return _cache[name]

    ruleset = load_ruleset(name)
    _cache[name] = ruleset
    return ruleset


def clear_cache() -> None:
    """Clear the ruleset cache."""
    _cache.clear()
