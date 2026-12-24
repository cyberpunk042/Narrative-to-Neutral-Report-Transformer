"""
Policy Engine — Deterministic rule evaluation.

Policy rules are explicit, traceable, and deterministic.
They decide what survives into output, not the NLP models.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from uuid import uuid4

from ntnrt.core.patterns import compiled
from ntnrt.ir.enums import PolicyAction
from ntnrt.ir.schema_v0_1 import PolicyDecision
from ntnrt.nlp.accusing_words import find_accusing_words
from ntnrt.nlp.modifiers import Fit
from ntnrt.nlp.quotes import find_quotes
from ntnrt.policy.loader import get_ruleset
from ntnrt.policy.models import (
    MatchType,
    PolicyRule,
    PolicyRuleset,
    RuleAction,
)


@dataclass
class RuleMatch:
    """Result of a rule matching against text."""
    rule: PolicyRule
    matched_text: str
    start: int
    end: int


@dataclass
class TransformDetail:
    """
    Detailed record of a text transformation for diff visualization.

    Contains all information needed to show what changed, where, and why.
    """
    original_text: str      # Text that was changed
    replacement_text: str   # What it became (empty string if deleted)
    start_offset: int       # Start position in original text
    end_offset: int         # End position in original text
    reason_code: str        # Machine-readable code (e.g., "intent_attribution")
    reason_message: str     # Human-readable explanation
    rule_id: str            # ID of the rule that triggered this
    keep_original: bool = False  # Report must also list the original word


# Decides how each match fits the sentence. See ntnrt.nlp.modifiers and ntnrt.nlp.claims.
Fitter = Callable[[str, list[RuleMatch]], list[Fit]]


class PolicyEngine:
    """
    Deterministic policy rule engine.

    Evaluates rules against text and produces explicit policy decisions.
    Rules are loaded from YAML configuration files.
    """

    def __init__(self, ruleset_name: str = "base") -> None:
        """
        Initialize the policy engine.

        Args:
            ruleset_name: Name of the ruleset to load
        """
        self._ruleset: PolicyRuleset | None = None
        self._ruleset_name = ruleset_name

    @property
    def ruleset(self) -> PolicyRuleset:
        """Lazy-load the ruleset."""
        if self._ruleset is None:
            self._ruleset = get_ruleset(self._ruleset_name)
        return self._ruleset

    def find_matches(self, text: str) -> list[RuleMatch]:
        """
        Find all rule matches in text.

        Args:
            text: Text to search

        Returns:
            List of matches, sorted by priority then position
        """
        matches: list[RuleMatch] = []

        for rule in self.ruleset.get_rules_sorted():
            rule_matches = self._match_rule(rule, text)
            matches.extend(rule_matches)

        # Sort by priority (desc) then position (asc)
        matches.sort(key=lambda m: (-m.rule.priority, m.start))

        return matches

    def _match_rule(self, rule: PolicyRule, text: str) -> list[RuleMatch]:
        """Match a single rule against text."""
        matches: list[RuleMatch] = []
        search_text = text if rule.match.case_sensitive else text.lower()

        for pattern in rule.match.patterns:
            search_pattern = pattern if rule.match.case_sensitive else pattern.lower()

            if rule.match.type == MatchType.KEYWORD:
                # Word boundary matching
                regex = compiled(rf'\b{re.escape(search_pattern)}\b', re.IGNORECASE)
                for m in regex.finditer(text):
                    # Check context if specified
                    if self._check_context(text, m.start(), m.end(), rule.match.context):
                        matches.append(RuleMatch(
                            rule=rule,
                            matched_text=m.group(),
                            start=m.start(),
                            end=m.end(),
                        ))

            elif rule.match.type == MatchType.PHRASE:
                # Exact phrase matching
                idx = 0
                while True:
                    pos = search_text.find(search_pattern, idx)
                    if pos == -1:
                        break
                    match_end = pos + len(pattern)
                    # Check exempt_following
                    if not self._check_exempt_following(text, match_end, rule.match.exempt_following):
                        matches.append(RuleMatch(
                            rule=rule,
                            matched_text=text[pos:match_end],
                            start=pos,
                            end=match_end,
                        ))
                    idx = pos + 1

            elif rule.match.type == MatchType.REGEX:
                # Regex matching
                try:
                    regex = compiled(pattern, re.IGNORECASE if not rule.match.case_sensitive else 0)
                    for m in regex.finditer(text):
                        matches.append(RuleMatch(
                            rule=rule,
                            matched_text=m.group(),
                            start=m.start(),
                            end=m.end(),
                        ))
                except re.error:
                    pass  # Invalid regex, skip

            elif rule.match.type == MatchType.ACCUSING:
                for start, end in find_accusing_words(text, pattern):
                    matches.append(RuleMatch(
                        rule=rule,
                        matched_text=text[start:end],
                        start=start,
                        end=end,
                    ))

            elif rule.match.type == MatchType.QUOTED:
                for start, end in find_quotes(text):
                    # Include the quotation marks
                    matches.append(RuleMatch(
                        rule=rule,
                        matched_text=text[start - 1:end + 1],
                        start=start - 1,
                        end=end + 1,
                    ))

        return matches

    def _check_exempt_following(
        self, text: str, match_end: int, exempt_following: list[str]
    ) -> bool:
        """
        Check if the match is followed by an exempt word.

        Returns True if exempt (should skip this match), False if not exempt.
        """
        if not exempt_following:
            return False

        # Look at the next 30 characters after the match
        lookahead = text[match_end:match_end + 30].lower().strip()

        # Check if any exempt word appears at the start of lookahead
        for exempt in exempt_following:
            exempt_lower = exempt.lower()
            if lookahead.startswith(exempt_lower):
                # Verify it's a word boundary (not part of a longer word)
                if len(lookahead) == len(exempt_lower) or not lookahead[len(exempt_lower)].isalpha():
                    return True

        return False

    def _check_context(
        self, text: str, start: int, end: int, context: list[str]
    ) -> bool:
        """Check if match has required context words nearby."""
        if not context:
            return True

        # Look in a window around the match
        window_start = max(0, start - 50)
        window_end = min(len(text), end + 50)
        window = text[window_start:window_end].lower()

        return any(ctx.lower() in window for ctx in context)

    def _check_condition(
        self, rule: PolicyRule, segment_contexts: list[str]
    ) -> bool:
        """
        Check if a rule's condition is met given segment contexts.

        Returns True if rule should be applied, False if it should be skipped.
        """
        condition = rule.condition
        if condition is None:
            return True  # No condition = always apply

        # Check context_includes: ALL must be present
        if condition.context_includes:
            for ctx in condition.context_includes:
                if ctx not in segment_contexts:
                    return False

        # Check context_excludes: NONE must be present
        if condition.context_excludes:
            for ctx in condition.context_excludes:
                if ctx in segment_contexts:
                    return False

        return True

    def apply_rules(self, text: str, fitter: Fitter | None = None) -> tuple[str, list[PolicyDecision], list[TransformDetail]]:
        """
        Apply all matching rules to text.

        Args:
            text: Text to transform

        Returns:
            Tuple of (transformed_text, policy_decisions, transform_details)
        """
        return self.apply_rules_with_context(text, [], fitter)

    def apply_rules_with_context(
        self, text: str, segment_contexts: list[str], fitter: Fitter | None = None
    ) -> tuple[str, list[PolicyDecision], list[TransformDetail]]:
        """
        Apply all matching rules to text, respecting segment contexts.

        Uses Token Group Merging with Protected Ranges:
        - First, identify PRESERVE matches (quotes, etc.) and protect their ranges
        - Any match inside a protected range is skipped
        - Group adjacent non-protected matches with same target
        - Merge each group into a single transformation

        Args:
            text: Text to transform
            segment_contexts: Context annotations for this segment
            fitter: Adapts removals and reframings to the sentence's grammar

        Returns:
            Tuple of (transformed_text, policy_decisions)
        """
        decisions: list[PolicyDecision] = []
        matches = self.find_matches(text)

        # Filter matches by condition
        valid_matches: list[RuleMatch] = []
        for match in matches:
            if self._check_condition(match.rule, segment_contexts):
                valid_matches.append(match)

        # STEP 1: Find protected ranges from PRESERVE rules
        # These are ranges (like quote content) that should not be modified
        protected_ranges: list[tuple[int, int]] = []
        preserve_decisions: list[PolicyDecision] = []

        for match in valid_matches:
            if match.rule.action == RuleAction.PRESERVE:
                protected_ranges.append((match.start, match.end))
                preserve_decisions.append(self._create_decision(match))

        decisions.extend(preserve_decisions)

        # STEP 2: Filter out matches that fall inside protected ranges
        unprotected_matches: list[RuleMatch] = []
        for match in valid_matches:
            if match.rule.action == RuleAction.PRESERVE:
                continue  # Already handled
            if not self._is_protected(match.start, match.end, protected_ranges):
                unprotected_matches.append(match)

        # STEP 2.5: Consume spans - prevent overlapping matches
        # Sort by priority (high first), then by length (long first for ties)
        # When multiple rules match overlapping text, highest priority wins
        #
        # V7: Classification rules (DETECT, CLASSIFY, DISQUALIFY, GROUP, EXTRACT) don't consume spans
        # because they don't modify text - they just read it for classification/grouping/extraction.
        # Only text-modifying rules (REMOVE, REPLACE, REFRAME, STRIP) consume spans.
        # V7.1 FIX: Added GROUP to this list - GROUP rules categorize but don't transform text.
        # V7.2 FIX: Added EXTRACT - extraction rules also don't modify text.
        # CONTEXT rules only label a segment. While they consumed spans, "slammed" was
        # labelled as force and its replacement silently never ran.

        CLASSIFICATION_ACTIONS = {RuleAction.DETECT, RuleAction.CLASSIFY, RuleAction.DISQUALIFY, RuleAction.GROUP, RuleAction.EXTRACT, RuleAction.CONTEXT}

        sorted_by_priority = sorted(
            unprotected_matches,
            key=lambda m: (-m.rule.priority, -(m.end - m.start))
        )

        consumed_chars: set[int] = set()
        non_overlapping_matches: list[RuleMatch] = []

        for match in sorted_by_priority:
            # Classification rules don't consume spans (they just read for classification)
            if match.rule.action in CLASSIFICATION_ACTIONS:
                non_overlapping_matches.append(match)
                continue

            # For text-modifying rules, check if span is already consumed
            match_chars = set(range(match.start, match.end))
            if match_chars & consumed_chars:
                # Overlap detected - skip this lower-priority match
                continue

            # No overlap - accept this match and consume its characters
            non_overlapping_matches.append(match)
            consumed_chars.update(match_chars)

        # STEP 2.7: Fit removals and reframings to the sentence. A blind edit can
        # break it ("They were brutal" -> "They were") or change a denial.
        transformations: list[tuple[int, int, str, list[PolicyRule]]] = []
        fittable = [
            m for m in non_overlapping_matches
            if m.rule.claim or m.rule.offence
            or m.rule.action in (RuleAction.REMOVE, RuleAction.STRIP, RuleAction.REFRAME)
        ]
        if fitter and fittable:
            fits = fitter(text, fittable)
            for match, fit in zip(fittable, fits, strict=True):
                if fit.apply_rule:
                    continue
                non_overlapping_matches.remove(match)
                if fit.edits:
                    decisions.append(self._create_decision(match))
                transformations.extend(
                    (edit.start, edit.end, edit.replacement, [match.rule]) for edit in fit.edits
                )

        # STEP 3: Group adjacent non-overlapping matches with same target
        match_groups = self._group_adjacent_matches(text, non_overlapping_matches)

        # Build transformations from groups

        for group in match_groups:
            # All matches in group have same replacement - use first
            first_match = group[0]
            replacement = self._get_replacement(first_match)

            if replacement is not None:
                # Span covers entire group (first start to last end)
                group_start = min(m.start for m in group)
                group_end = max(m.end for m in group)

                transformations.append((
                    group_start,
                    group_end,
                    replacement,
                    [m.rule for m in group],
                ))

            # Create decisions for each match in group
            for match in group:
                decisions.append(self._create_decision(match))

        # Build TransformDetail records for diff visualization
        transform_details: list[TransformDetail] = []
        for start, end, replacement, rules in transformations:
            original_text = text[start:end]
            # Use first rule's info (all rules in group have same intent)
            primary_rule = rules[0]
            transform_details.append(TransformDetail(
                original_text=original_text,
                replacement_text=replacement,
                start_offset=start,
                end_offset=end,
                reason_code=primary_rule.category or "policy",
                reason_message=primary_rule.description or f"Applied rule: {primary_rule.id}",
                rule_id=primary_rule.id,
                # "described as" is only added: every original word is still there
                keep_original=primary_rule.keep_original and bool(original_text.strip()),
            ))

        # Apply transformations in reverse order (to preserve positions)
        result = text
        for start, end, replacement, rules in sorted(
            transformations, key=lambda t: (t[0], t[1]), reverse=True
        ):
            result = result[:start] + replacement + result[end:]

        return result, decisions, transform_details

    def _group_adjacent_matches(
        self, text: str, matches: list[RuleMatch]
    ) -> list[list[RuleMatch]]:
        """
        Group adjacent matches that have the same replacement target.

        Two matches are considered adjacent if they're separated only by whitespace.
        Matches with the same target (replacement text) are merged into groups.

        Returns list of groups, where each group's matches should be merged.
        """
        if not matches:
            return []

        # Sort by position
        sorted_matches = sorted(matches, key=lambda m: m.start)

        # Get replacement for each match
        match_replacements: list[tuple[RuleMatch, str | None]] = [
            (m, self._get_replacement(m)) for m in sorted_matches
        ]

        groups: list[list[RuleMatch]] = []
        consumed_positions: set[int] = set()

        for i, (match, replacement) in enumerate(match_replacements):
            if i in consumed_positions:
                continue

            if replacement is None:
                # Non-modifying matches stay solo
                groups.append([match])
                consumed_positions.add(i)
                continue

            # Start a new group with this match
            current_group = [match]
            consumed_positions.add(i)
            current_end = match.end

            # Look ahead for adjacent matches with same replacement
            for j in range(i + 1, len(match_replacements)):
                if j in consumed_positions:
                    continue

                next_match, next_replacement = match_replacements[j]

                # Check if adjacent (only whitespace between)
                gap = text[current_end:next_match.start]
                if gap.strip() != "":
                    # Non-whitespace gap - not adjacent
                    break

                # Check if same replacement target
                if next_replacement == replacement:
                    current_group.append(next_match)
                    consumed_positions.add(j)
                    current_end = next_match.end
                else:
                    # Different replacement - can't merge
                    break

            groups.append(current_group)

        return groups

    def _is_protected(
        self, start: int, end: int, protected_ranges: list[tuple[int, int]]
    ) -> bool:
        """
        Check if a span falls inside any protected range.

        A span is protected if it overlaps with (is contained in) a protected range.
        Protected ranges come from PRESERVE rules (e.g., quote content).
        """
        for p_start, p_end in protected_ranges:
            # Check if match is fully or partially inside the protected range
            if start >= p_start and end <= p_end:
                return True  # Fully contained
            if start < p_end and end > p_start:
                return True  # Partially overlapping
        return False

    def _get_replacement(self, match: RuleMatch) -> str | None:
        """Get the replacement text for a match."""
        rule = match.rule

        if rule.action == RuleAction.REMOVE:
            return ""
        elif rule.action == RuleAction.STRIP:
            # STRIP is like REMOVE for text transformation
            # (removes the matched word to neutralize text)
            return ""
        elif rule.action == RuleAction.REPLACE:
            return rule.replacement or ""
        elif rule.action == RuleAction.REFRAME:
            if rule.reframe_template:
                return rule.reframe_template.replace("{original}", match.matched_text)
            return match.matched_text
        elif rule.action == RuleAction.PRESERVE:
            return None  # Don't modify
        elif rule.action == RuleAction.FLAG:
            return None  # Just flag, don't modify
        elif rule.action == RuleAction.REFUSE:
            return None  # Handled separately

        return None

    def _create_decision(self, match: RuleMatch) -> PolicyDecision:
        """Create a policy decision from a match."""
        action = PolicyAction.MODIFY
        if match.rule.action == RuleAction.REMOVE:
            action = PolicyAction.REMOVE
        elif match.rule.action == RuleAction.PRESERVE:
            action = PolicyAction.PRESERVE
        elif match.rule.action == RuleAction.FLAG:
            action = PolicyAction.FLAG
        elif match.rule.action == RuleAction.REFUSE:
            action = PolicyAction.REFUSE

        return PolicyDecision(
            id=str(uuid4()),
            rule_id=match.rule.id,
            action=action,
            reason=match.rule.description,
            affected_ids=[],
        )

    def should_refuse(self, matches: list[RuleMatch]) -> bool:
        """Check if any match requires refusal."""
        return any(m.rule.action == RuleAction.REFUSE for m in matches)

    # =========================================================================
    # Semantic Matching Methods (Phase D: Policy Engine Evolution)
    # =========================================================================

    def find_semantic_matches(
        self,
        entities: list,  # list[Entity]
        events: list,    # list[Event]
        segment_text: str = "",
    ) -> list[RuleMatch]:
        """
        Find semantic rule matches using the Entity/Event graph.

        This enables policies like:
        - "REDACT entities with role=VICTIM"
        - "FLAG events with actor.role=AUTHORITY"
        - "PRESERVE entities with type=PERSON"

        Args:
            entities: Entities from p32
            events: Events from p34
            segment_text: Original segment text (for position info)

        Returns:
            List of semantic matches
        """
        matches: list[RuleMatch] = []

        for rule in self.ruleset.get_rules_sorted():
            if rule.match.type == MatchType.ENTITY_ROLE:
                matches.extend(self._match_entity_role(rule, entities, segment_text))
            elif rule.match.type == MatchType.ENTITY_TYPE:
                matches.extend(self._match_entity_type(rule, entities, segment_text))
            elif rule.match.type == MatchType.EVENT_TYPE:
                matches.extend(self._match_event_type(rule, events, segment_text))

        # Sort by priority (desc)
        matches.sort(key=lambda m: -m.rule.priority)

        return matches

    def _match_entity_role(
        self,
        rule: PolicyRule,
        entities: list,  # list[Entity]
        segment_text: str,
    ) -> list[RuleMatch]:
        """Match entities by their role."""
        matches: list[RuleMatch] = []

        for entity in entities:
            entity_role = entity.role.value if hasattr(entity.role, 'value') else str(entity.role)

            for pattern in rule.match.patterns:
                if pattern.lower() == entity_role.lower():
                    # Create match representing this entity
                    matched_text = entity.label or f"Entity({entity.id})"
                    matches.append(RuleMatch(
                        rule=rule,
                        matched_text=matched_text,
                        start=0,  # Position info from entity mentions if available
                        end=len(matched_text),
                    ))

        return matches

    def _match_entity_type(
        self,
        rule: PolicyRule,
        entities: list,  # list[Entity]
        segment_text: str,
    ) -> list[RuleMatch]:
        """Match entities by their type."""
        matches: list[RuleMatch] = []

        for entity in entities:
            entity_type = entity.type.value if hasattr(entity.type, 'value') else str(entity.type)

            for pattern in rule.match.patterns:
                if pattern.lower() == entity_type.lower():
                    matched_text = entity.label or f"Entity({entity.id})"
                    matches.append(RuleMatch(
                        rule=rule,
                        matched_text=matched_text,
                        start=0,
                        end=len(matched_text),
                    ))

        return matches

    def _match_event_type(
        self,
        rule: PolicyRule,
        events: list,  # list[Event]
        segment_text: str,
    ) -> list[RuleMatch]:
        """Match events by their type."""
        matches: list[RuleMatch] = []

        for event in events:
            event_type = event.type.value if hasattr(event.type, 'value') else str(event.type)

            for pattern in rule.match.patterns:
                if pattern.lower() == event_type.lower():
                    matched_text = event.description or f"Event({event.id})"
                    matches.append(RuleMatch(
                        rule=rule,
                        matched_text=matched_text,
                        start=0,
                        end=len(matched_text),
                    ))

        return matches

    def evaluate_semantic(
        self,
        entities: list,
        events: list,
        segment_text: str = "",
    ) -> list[PolicyDecision]:
        """
        Evaluate semantic rules and return policy decisions.

        This is the entry point for semantic policy evaluation.

        Args:
            entities: Entities to evaluate
            events: Events to evaluate
            segment_text: Original segment text

        Returns:
            List of policy decisions
        """
        matches = self.find_semantic_matches(entities, events, segment_text)
        decisions = []

        for match in matches:
            decision = self._create_decision(match)
            decisions.append(decision)

        return decisions

    # =========================================================================
    # V7 / Stage 1: Classification Methods
    # =========================================================================

    def apply_classification_rules(
        self,
        text: str,
        atom_type: str = "event",
    ) -> list[dict]:
        """
        Apply classification rules and return classification results.

        Does NOT modify atoms directly - returns a list of classification
        results that the caller can apply to atom fields.

        Args:
            text: Text to classify (e.g., event.description)
            atom_type: Type of atom being classified ("event", "entity", "quote")

        Returns:
            List of dicts with:
            - field: Which field to set
            - value: What value to set
            - reason: Why this classification
            - confidence: How confident
            - source: Which rule triggered this
        """
        results: list[dict] = []

        # Find all classification rule matches
        for rule in self.ruleset.get_rules_sorted():
            if rule.action not in [RuleAction.CLASSIFY, RuleAction.DISQUALIFY, RuleAction.DETECT]:
                continue

            if not rule.classification:
                continue  # Classification rules need a classification output

            rule_matches = self._match_rule(rule, text)

            for match in rule_matches:
                classification = rule.classification

                # Build reason from template
                reason = classification.reason or ""
                if "{matched}" in reason:
                    reason = reason.replace("{matched}", match.matched_text)

                result = {
                    "field": classification.field,
                    "value": classification.value,
                    "reason": reason or f"matched:{match.matched_text}",
                    "confidence": classification.confidence,
                    "source": rule.id,
                    "matched_text": match.matched_text,
                }

                # For DISQUALIFY, force is_camera_friendly to False
                if rule.action == RuleAction.DISQUALIFY:
                    result["field"] = "is_camera_friendly"
                    result["value"] = False

                # For DETECT, force value to True
                if rule.action == RuleAction.DETECT:
                    result["value"] = True

                results.append(result)

        return results

    def apply_strip_rules(self, text: str) -> str:
        """
        Apply STRIP rules to neutralize text.

        STRIP rules remove words/phrases but keep the sentence intact.
        Used for creating neutralized_description from description.

        Args:
            text: Text to neutralize

        Returns:
            Neutralized text with stripped words removed
        """
        result = text

        # Collect all STRIP rule matches
        strip_matches: list[tuple[int, int, str]] = []  # (start, end, rule_id)

        for rule in self.ruleset.get_rules_sorted():
            if rule.action != RuleAction.STRIP:
                continue

            rule_matches = self._match_rule(rule, result)
            for match in rule_matches:
                strip_matches.append((match.start, match.end, rule.id))

        if not strip_matches:
            return text  # No changes

        # Sort by position descending (apply from end to preserve positions)
        strip_matches.sort(key=lambda x: x[0], reverse=True)

        for start, end, rule_id in strip_matches:
            # Remove the matched text
            before = result[:start]
            after = result[end:]

            # Clean up: remove double spaces, adjust spacing
            combined = before + after
            # Remove double spaces
            while "  " in combined:
                combined = combined.replace("  ", " ")

            result = combined.strip()

        return result

    # =========================================================================
    # V7 / Stage 4: Context, Grouping, and Extraction Actions
    # =========================================================================
    # These methods enable pattern migration from Python to YAML.
    # Each method returns results that the caller can apply to segments/atoms.
    # =========================================================================

    def apply_context_rules(self, text: str, domain: str | None = None) -> list[str]:
        """
        Apply CONTEXT rules to detect segment contexts.

        Context rules detect patterns that indicate segment type/nature,
        replacing hardcoded Python patterns like PHYSICAL_FORCE_PATTERNS.

        Args:
            text: Text to analyze
            domain: Optional domain to filter rules

        Returns:
            List of context values to add to segment.contexts
        """
        contexts: list[str] = []

        for rule in self.ruleset.get_rules_sorted():
            if rule.action != RuleAction.CONTEXT:
                continue

            # Filter by domain if specified
            if domain and rule.domain and rule.domain != domain:
                continue

            if not rule.classification:
                continue

            rule_matches = self._match_rule(rule, text)

            if rule_matches:
                # Get context values from classification
                value = rule.classification.value
                if isinstance(value, list):
                    contexts.extend(value)
                elif isinstance(value, str):
                    contexts.append(value)

        # Deduplicate while preserving order
        seen = set()
        result = []
        for ctx in contexts:
            if ctx not in seen:
                seen.add(ctx)
                result.append(ctx)

        return result

    def apply_group_rules(self, text: str, domain: str | None = None) -> str | None:
        """
        Apply GROUP rules to determine statement group.

        Group rules classify statements into semantic groups,
        replacing hardcoded Python patterns like ENCOUNTER_PATTERNS.

        Args:
            text: Text to analyze
            domain: Optional domain to filter rules

        Returns:
            Group name if matched, None otherwise.
            Returns highest-priority match only.
        """
        for rule in self.ruleset.get_rules_sorted():
            if rule.action != RuleAction.GROUP:
                continue

            # Filter by domain if specified
            if domain and rule.domain and rule.domain != domain:
                continue

            if not rule.classification:
                continue

            rule_matches = self._match_rule(rule, text)

            if rule_matches:
                # Return the first (highest priority) group match
                return rule.classification.value

        return None

    def apply_extract_rules(self, text: str, domain: str | None = None) -> list[dict]:
        """
        Apply EXTRACT rules to populate extraction fields.

        Extract rules detect patterns that indicate entity roles,
        temporal expressions, etc., replacing hardcoded Python patterns
        like MEDICAL_ROLE_PATTERNS.

        Args:
            text: Text to analyze
            domain: Optional domain to filter rules

        Returns:
            List of extraction results with:
            - field: Which field to populate
            - value: What value to set
            - confidence: How confident
            - source: Which rule triggered this
            - matched_text: What text matched
        """
        results: list[dict] = []

        for rule in self.ruleset.get_rules_sorted():
            if rule.action != RuleAction.EXTRACT:
                continue

            # Filter by domain if specified
            if domain and rule.domain and rule.domain != domain:
                continue

            if not rule.classification:
                continue

            rule_matches = self._match_rule(rule, text)

            for match in rule_matches:
                classification = rule.classification

                # Build reason from template
                reason = classification.reason or ""
                if "{matched}" in reason:
                    reason = reason.replace("{matched}", match.matched_text)

                results.append({
                    "field": classification.field,
                    "value": classification.value,
                    "confidence": classification.confidence,
                    "source": rule.id,
                    "matched_text": match.matched_text,
                    "reason": reason or f"matched:{match.matched_text}",
                })

        return results

    def get_rules_by_tag(self, tag: str) -> list[PolicyRule]:
        """Get all rules with a specific tag."""
        return self.ruleset.get_rules_by_tag(tag)

    def get_rules_by_domain(self, domain: str) -> list[PolicyRule]:
        """Get all rules for a specific domain."""
        return self.ruleset.get_rules_by_domain(domain)

    def get_classification_rules(self) -> list[PolicyRule]:
        """Get all classification rules (CLASSIFY, DISQUALIFY, DETECT, STRIP)."""
        return [
            r for r in self.ruleset.get_rules_sorted()
            if r.action in [RuleAction.CLASSIFY, RuleAction.DISQUALIFY, RuleAction.DETECT, RuleAction.STRIP]
        ]

    def get_context_rules(self) -> list[PolicyRule]:
        """Get all CONTEXT rules."""
        return [r for r in self.ruleset.get_rules_sorted() if r.action == RuleAction.CONTEXT]

    def get_group_rules(self) -> list[PolicyRule]:
        """Get all GROUP rules."""
        return [r for r in self.ruleset.get_rules_sorted() if r.action == RuleAction.GROUP]

    def get_extract_rules(self) -> list[PolicyRule]:
        """Get all EXTRACT rules."""
        return [r for r in self.ruleset.get_rules_sorted() if r.action == RuleAction.EXTRACT]


# Default engine instance and profile configuration
_engine: PolicyEngine | None = None
_default_profile: str = "law_enforcement"


def set_default_profile(profile: str) -> None:
    """Set the default profile for policy engine creation."""
    global _default_profile, _engine
    _default_profile = profile
    _engine = None  # Reset cached engine to use new profile


def get_default_profile() -> str:
    """Get the current default profile."""
    return _default_profile


def get_policy_engine(ruleset: str | None = None) -> PolicyEngine:
    """Get or create a policy engine.

    Args:
        ruleset: Profile/ruleset name to use. If None, uses default profile.
    """
    global _engine
    profile_to_use = ruleset or _default_profile
    if _engine is None or _engine._ruleset_name != profile_to_use:
        _engine = PolicyEngine(profile_to_use)
    return _engine

