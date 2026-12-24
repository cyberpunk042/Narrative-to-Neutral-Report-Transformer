"""
FastCoref Backend — Enhanced coreference resolution for pronoun handling.

V9: Uses FastCoref to resolve pronouns (he, she, they) to actual entities
BEFORE event extraction, giving us better actor attribution.

Usage:
    from ntnrt.nlp.backends.coref_backend import CorefResolver

    resolver = CorefResolver()
    resolved_text = resolver.resolve(text)
    # "She called 911" → "Patricia Chen called 911"
"""

import re
from dataclasses import dataclass

from ntnrt.core.logging import get_pass_logger

log = get_pass_logger("coref_backend")


@dataclass
class CorefCluster:
    """A cluster of coreferent mentions."""
    main_mention: str  # The main/canonical mention (usually a named entity)
    mentions: list[tuple[int, int, str]]  # (start, end, text) for each mention
    is_named: bool = False  # True if main_mention is a named entity


class CorefResolver:
    """
    Coreference resolver using FastCoref.

    Provides:
    1. resolve(text) → text with pronouns replaced by entity names
    2. get_clusters(text) → list of coreference clusters
    """

    _model = None
    _available = None

    def __init__(self) -> None:
        self._ensure_model()

    @classmethod
    def _ensure_model(cls) -> None:
        """Lazy-load the FastCoref model."""
        if cls._available is not None:
            return

        try:
            from fastcoref import FCoref  # type: ignore[import-not-found]
            cls._model = FCoref(device='cpu')  # Use CPU for compatibility
            cls._available = True
            log.info("fastcoref_loaded", status="success")
        except ImportError:
            log.warning("fastcoref_not_available",
                       message="Install with: pip install fastcoref")
            cls._available = False
        except Exception as e:
            log.warning("fastcoref_load_failed", error=str(e))
            cls._available = False

    @property
    def available(self) -> bool:
        """Check if FastCoref is available."""
        return self._available or False

    def get_clusters(self, text: str) -> list[CorefCluster]:
        """
        Get coreference clusters from text.

        Returns list of clusters, each containing:
        - main_mention: The canonical entity name (extracted from descriptions)
        - mentions: All mentions (including pronouns) that refer to it
        """
        if not self.available or self._model is None:
            return []

        try:
            preds = self._model.predict(texts=[text])
            clusters = []

            for cluster_spans in preds[0].get_clusters(as_strings=False):
                mentions = []
                main_mention = None
                is_named = False

                for start, end in cluster_spans:
                    mention_text = text[start:end]
                    mentions.append((start, end, mention_text))

                    # Try to extract a clean named entity from this mention
                    extracted = self._extract_named_entity(mention_text)

                    if extracted:
                        if not main_mention or not is_named:
                            main_mention = extracted
                            is_named = True
                    elif not main_mention:
                        main_mention = mention_text

                if main_mention:
                    clusters.append(CorefCluster(
                        main_mention=main_mention,
                        mentions=mentions,
                        is_named=is_named,
                    ))

            return clusters

        except Exception as e:
            log.warning("coref_extraction_failed", error=str(e))
            return []

    def _extract_named_entity(self, text: str) -> str | None:
        """
        Extract a clean named entity from a mention.

        Examples:
            "an elderly woman named Mrs. Patricia Chen who lives..."
            → "Mrs. Patricia Chen"

            "Officer Jenkins, badge number 4821"
            → "Officer Jenkins"
        """
        text = text.strip()

        # Pattern 1: "named X" or "called X"
        named_match = re.search(r'\b(?:named|called)\s+([A-Z][^\s,]*(?:\s+[A-Z][^\s,]*)*)', text)
        if named_match:
            return named_match.group(1).strip()

        # Pattern 2: "Title Name" at start or standalone
        title_pattern = r'^((?:Officer|Sergeant|Detective|Deputy|Mrs?\.|Ms\.|Dr\.)\s+[A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)'
        title_match = re.search(title_pattern, text)
        if title_match:
            # Remove trailing badge number etc
            name = title_match.group(1)
            name = re.sub(r',?\s*badge.*$', '', name, flags=re.IGNORECASE)
            return name.strip()

        # Pattern 3: Simple "Firstname Lastname"
        if len(text) < 30:  # Short mentions only
            name_match = re.match(r'^([A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)\s*(?:,|$)', text)
            if name_match:
                return name_match.group(1).strip()

        # Check if entire text is a pronoun (not a named entity)
        if text.lower() in {'he', 'she', 'they', 'him', 'her', 'them', 'his', 'her', 'their'}:
            return None

        return None

    def resolve(self, text: str, entity_map: dict[str, str] | None = None) -> str:
        """
        Resolve pronouns in text to their antecedents.

        Args:
            text: The text to process
            entity_map: Optional mapping of mention → preferred name
                       e.g. {"Patricia": "Patricia Chen"}

        Returns:
            Text with pronouns replaced by entity names

        Example:
            "Patricia Chen came out. She called 911."
            → "Patricia Chen came out. Patricia Chen called 911."
        """
        if not self.available:
            return text

        entity_map = entity_map or {}

        try:
            clusters = self.get_clusters(text)

            # Build replacement map: pronoun positions → replacement text
            replacements = []  # (start, end, replacement)

            for cluster in clusters:
                if not cluster.is_named:
                    continue  # Skip clusters without a named entity

                # Get the canonical name for this cluster
                canonical = cluster.main_mention

                # Check if we have a preferred name in entity_map
                for key, preferred in entity_map.items():
                    if key.lower() in canonical.lower():
                        canonical = preferred
                        break

                # Replace pronouns in this cluster
                for start, end, mention_text in cluster.mentions:
                    mention_lower = mention_text.lower()

                    # V9 Safety: Skip plural pronouns referring to singular entities
                    # "They slammed me" → refers to multiple officers, not a single entity
                    if mention_lower in {'they', 'them', 'their', 'themselves'}:
                        # Only replace if canonical looks like a group (e.g., "Officers Jenkins and Rodriguez")
                        if not (' and ' in canonical.lower() or 'officers' in canonical.lower()):
                            continue  # Skip - would create weird text like "Officer Jenkins slammed"

                    # Handle possessive pronouns (his, her)
                    if mention_lower in {'his', 'her'}:
                        # Add possessive 's to the canonical form
                        possessive = canonical + "'s" if not canonical.endswith("s") else canonical + "'"
                        replacements.append((start, end, possessive))
                    # Handle subject/object pronouns (singular only)
                    elif mention_lower in {'he', 'she', 'him',
                                         'himself', 'herself'}:
                        replacements.append((start, end, canonical))

            # Apply replacements in reverse order (to preserve positions)
            replacements.sort(key=lambda x: x[0], reverse=True)

            result = text
            for start, end, replacement in replacements:
                result = result[:start] + replacement + result[end:]

            return result

        except Exception as e:
            log.warning("coref_resolution_failed", error=str(e))
            return text
