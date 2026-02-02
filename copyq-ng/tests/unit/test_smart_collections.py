"""Unit tests for SmartCollectionManager – built-in collections, custom
rules, and item-evaluation logic."""

import pytest

from copyqng.intelligence.smart_collections import SmartCollectionManager, CollectionRule
from copyqng.models.clipboard_item import ClipboardItem


# ---------------------------------------------------------------------------
# Fixture
# ---------------------------------------------------------------------------


@pytest.fixture
def manager() -> SmartCollectionManager:
    return SmartCollectionManager()


def _item(content: str = "hello", content_type: str = "text",
          source_app: str | None = None) -> ClipboardItem:
    """Quick factory for a ClipboardItem dict-like object."""
    return ClipboardItem(
        id=1,
        content=content,
        content_type=content_type,
        source_app=source_app,
        content_hash="x",
        size_bytes=len(content),
        tab_id=1,
        is_pinned=False,
        is_favourite=False,
        is_encrypted=False,
    )


# ---------------------------------------------------------------------------
# Built-in collections
# ---------------------------------------------------------------------------


class TestBuiltinCollections:
    def test_builtin_collections_exist(self, manager: SmartCollectionManager):
        """There must be exactly 5 built-in (non-user-created) collections."""
        builtins = manager.get_builtin_collections()
        assert len(builtins) == 5

    def test_builtin_collection_names_are_strings(self, manager: SmartCollectionManager):
        for coll in manager.get_builtin_collections():
            assert isinstance(coll.name, str)
            assert len(coll.name) > 0


# ---------------------------------------------------------------------------
# Custom rule management
# ---------------------------------------------------------------------------


class TestCustomRules:
    def test_add_custom_rule(self, manager: SmartCollectionManager):
        rule = CollectionRule(
            name="My Codes",
            content_type_filter="code",
            source_app_pattern=None,
        )
        manager.add_rule(rule)
        assert rule in manager.get_rules()

    def test_remove_rule(self, manager: SmartCollectionManager):
        rule = CollectionRule(
            name="Removable",
            content_type_filter="text",
            source_app_pattern=None,
        )
        manager.add_rule(rule)
        assert rule in manager.get_rules()
        manager.remove_rule(rule)
        assert rule not in manager.get_rules()

    def test_add_multiple_rules(self, manager: SmartCollectionManager):
        r1 = CollectionRule(name="R1", content_type_filter="url", source_app_pattern=None)
        r2 = CollectionRule(name="R2", content_type_filter="email", source_app_pattern=None)
        manager.add_rule(r1)
        manager.add_rule(r2)
        rules = manager.get_rules()
        assert r1 in rules
        assert r2 in rules


# ---------------------------------------------------------------------------
# Item evaluation
# ---------------------------------------------------------------------------


class TestEvaluateItem:
    def test_evaluate_item_matches_url_type(self, manager: SmartCollectionManager):
        item = _item(content="https://example.com", content_type="url")
        collections = manager.evaluate_item(item)
        names = [c.name for c in collections]
        # The built-in URL collection should match
        assert any("url" in n.lower() for n in names)

    def test_evaluate_item_matches_code_type(self, manager: SmartCollectionManager):
        item = _item(content="def foo(): pass", content_type="code")
        collections = manager.evaluate_item(item)
        names = [c.name for c in collections]
        assert any("code" in n.lower() for n in names)

    def test_evaluate_item_no_match(self, manager: SmartCollectionManager):
        """A plain-text item should NOT match URL or code collections."""
        item = _item(content="just some text", content_type="text")
        collections = manager.evaluate_item(item)
        names = [c.name.lower() for c in collections]
        # Should not appear in URL or Code specific collections
        assert "urls" not in names
        assert "code" not in names


# ---------------------------------------------------------------------------
# get_collection_for_type
# ---------------------------------------------------------------------------


class TestGetCollectionForType:
    def test_get_collection_for_type_url(self, manager: SmartCollectionManager):
        coll = manager.get_collection_for_type("url")
        assert coll is not None
        assert "url" in coll.name.lower()

    def test_get_collection_for_type_unknown_returns_none(self, manager: SmartCollectionManager):
        coll = manager.get_collection_for_type("unknown_exotic_type")
        assert coll is None


# ---------------------------------------------------------------------------
# source_app pattern matching
# ---------------------------------------------------------------------------


class TestSourceAppPattern:
    def test_evaluate_with_source_app_pattern(self, manager: SmartCollectionManager):
        rule = CollectionRule(
            name="From Chrome",
            content_type_filter=None,
            source_app_pattern="Chrome",
        )
        manager.add_rule(rule)
        item = _item(content="anything", content_type="text", source_app="Google Chrome")
        collections = manager.evaluate_item(item)
        names = [c.name for c in collections]
        assert "From Chrome" in names
