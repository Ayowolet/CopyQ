"""Smart Collections: auto-organise clips by type, source app, or user rules."""
from __future__ import annotations

import re
import fnmatch
from dataclasses import dataclass, field
from copyqng.intelligence.classifier import ContentClassifier, ClassificationResult
from copyqng.models.clipboard_item import ContentType, ClipboardItem
import structlog

logger = structlog.get_logger(__name__)


# ---------------------------------------------------------------------------
# Rule / Collection dataclasses
# ---------------------------------------------------------------------------

@dataclass
class CollectionRule:
    """A user-defined (or built-in) rule for auto-categorisation.

    Attributes:
        name:                 Human-readable rule name.
        content_types:        ContentType values that trigger this rule.
        source_app_patterns:  Glob patterns matched against the clipboard
                              item's ``source_app`` field.
        keyword_patterns:     Regex patterns matched against the item content.
        tag_name:             Tag to auto-apply when the rule fires.
    """
    name: str
    content_types: list[ContentType] = field(default_factory=list)
    source_app_patterns: list[str] = field(default_factory=list)
    keyword_patterns: list[str] = field(default_factory=list)
    tag_name: str = ""


@dataclass
class Collection:
    """A smart collection with its matching items.

    Attributes:
        name:        Display name shown in the UI.
        description: Short human-readable description.
        rule:        The :class:`CollectionRule` that populates this collection,
                     or ``None`` for manually-curated collections.
        item_ids:    IDs of clipboard items currently in this collection.
    """
    name: str
    description: str
    rule: CollectionRule | None = None
    item_ids: list[int] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Manager
# ---------------------------------------------------------------------------

class SmartCollectionManager:
    """Manages smart collections and evaluates items against rules.

    Built-in collections are seeded at construction time.  User-defined
    rules can be added or removed at runtime.
    """

    # Built-in collection definitions – one per high-value content type.
    BUILTIN_COLLECTIONS: list[CollectionRule] = [
        CollectionRule(name="URLs",           content_types=[ContentType.URL],        tag_name="url"),
        CollectionRule(name="Emails",         content_types=[ContentType.EMAIL],     tag_name="email"),
        CollectionRule(name="Code Snippets",  content_types=[ContentType.CODE],      tag_name="code"),
        CollectionRule(name="Credentials",    content_types=[ContentType.CREDENTIAL], tag_name="credential"),
        CollectionRule(name="Phone Numbers",  content_types=[ContentType.PHONE],     tag_name="phone"),
    ]

    # Descriptions paired with each built-in by name (used by get_collection_for_type).
    _BUILTIN_DESCRIPTIONS: dict[str, str] = {
        "URLs":            "Automatically collected URLs and links.",
        "Emails":          "Automatically collected email addresses.",
        "Code Snippets":   "Automatically collected code snippets.",
        "Credentials":     "Automatically collected credentials and secrets.",
        "Phone Numbers":   "Automatically collected phone numbers.",
    }

    def __init__(self, classifier: ContentClassifier) -> None:
        self._classifier: ContentClassifier = classifier
        # Start with a mutable copy of the built-in rules; user rules are
        # appended here as well.
        self._rules: list[CollectionRule] = list(self.BUILTIN_COLLECTIONS)
        logger.info("smart_collections_initialised", rule_count=len(self._rules))

    # -----------------------------------------------------------------
    # Rule management
    # -----------------------------------------------------------------

    def add_rule(self, rule: CollectionRule) -> None:
        """Append *rule* to the active rule set.

        If a rule with the same ``name`` already exists it is replaced.
        """
        # Remove existing rule with the same name (idempotent upsert)
        self._rules = [r for r in self._rules if r.name != rule.name]
        self._rules.append(rule)
        logger.debug("collection_rule_added", name=rule.name)

    def remove_rule(self, name: str) -> bool:
        """Remove the rule identified by *name*.

        Returns:
            ``True`` when a rule was actually removed; ``False`` when no rule
            with that name existed.
        """
        before: int = len(self._rules)
        self._rules = [r for r in self._rules if r.name != name]
        removed: bool = len(self._rules) < before
        if removed:
            logger.debug("collection_rule_removed", name=name)
        else:
            logger.debug("collection_rule_not_found", name=name)
        return removed

    def get_rules(self) -> list[CollectionRule]:
        """Return a snapshot of all active rules (built-in + user-defined)."""
        return list(self._rules)

    # -----------------------------------------------------------------
    # Evaluation
    # -----------------------------------------------------------------

    def evaluate_item(self, item: ClipboardItem, classification: ClassificationResult) -> list[CollectionRule]:
        """Return every rule whose criteria are satisfied by *item*.

        A rule fires when **any** of its criteria match:

        * The item's classified ``primary_type`` is in ``rule.content_types``.
        * The item's ``source_app`` matches any of ``rule.source_app_patterns``
          (fnmatch-style glob).
        * The item's ``content`` matches any of ``rule.keyword_patterns``
          (compiled as case-insensitive regexes).

        An empty rule (all criteria lists empty) never fires.
        """
        matched: list[CollectionRule] = []

        for rule in self._rules:
            if self._rule_matches(rule, item, classification):
                matched.append(rule)

        logger.debug(
            "evaluate_item_complete",
            item_id=item.id,
            primary_type=classification.primary_type.value,
            matched_rules=[r.name for r in matched],
        )
        return matched

    # -----------------------------------------------------------------
    # Collection lookup
    # -----------------------------------------------------------------

    def get_collection_for_type(self, content_type: ContentType) -> Collection | None:
        """Return a :class:`Collection` for the built-in rule matching *content_type*.

        Returns ``None`` when no built-in collection covers the requested type.
        """
        for rule in self.BUILTIN_COLLECTIONS:
            if content_type in rule.content_types:
                return Collection(
                    name=rule.name,
                    description=self._BUILTIN_DESCRIPTIONS.get(rule.name, ""),
                    rule=rule,
                    item_ids=[],
                )
        logger.debug("no_builtin_collection_for_type", content_type=content_type.value)
        return None

    # -----------------------------------------------------------------
    # Private helpers
    # -----------------------------------------------------------------

    @staticmethod
    def _rule_matches(
        rule: CollectionRule,
        item: ClipboardItem,
        classification: ClassificationResult,
    ) -> bool:
        """Evaluate a single rule against an item.  Returns ``True`` on first
        matching criterion."""
        # --- content-type match -----------------------------------------------
        if rule.content_types and classification.primary_type in rule.content_types:
            return True

        # --- source-app glob match --------------------------------------------
        if rule.source_app_patterns and item.source_app:
            for pattern in rule.source_app_patterns:
                if fnmatch.fnmatch(item.source_app, pattern):
                    return True

        # --- keyword / regex match --------------------------------------------
        if rule.keyword_patterns and item.content:
            for kw_pattern in rule.keyword_patterns:
                try:
                    if re.search(kw_pattern, item.content, re.IGNORECASE):
                        return True
                except re.error:
                    logger.warning(
                        "invalid_keyword_pattern",
                        rule=rule.name,
                        pattern=kw_pattern,
                    )

        return False
