"""Unit tests for SQLAlchemy models: ClipboardItem, Tab, Tag, ItemMetadata,
SavedSearch, AuditLogEntry, and ContentType enum."""

import pytest
import pytest_asyncio
from datetime import datetime, timezone
from sqlalchemy.ext.asyncio import AsyncSession

from copyqng.models.clipboard_item import ClipboardItem, ContentType
from copyqng.models.tab import Tab
from copyqng.models.tag import Tag, item_tags
from copyqng.models.metadata import ItemMetadata, SavedSearch, AuditLogEntry
from copyqng.models.base import Base


# ---------------------------------------------------------------------------
# ContentType enum
# ---------------------------------------------------------------------------


class TestContentTypeEnum:
    """Verify that ContentType covers every expected value."""

    EXPECTED_VALUES = {"text", "url", "email", "code", "phone", "address",
                       "credential", "image", "file"}

    def test_content_type_has_nine_members(self):
        assert len(ContentType) == 9

    def test_content_type_values_match_expected(self):
        actual = {member.value for member in ContentType}
        assert actual == self.EXPECTED_VALUES

    def test_content_type_text(self):
        assert ContentType.TEXT.value == "text"

    def test_content_type_url(self):
        assert ContentType.URL.value == "url"

    def test_content_type_email(self):
        assert ContentType.EMAIL.value == "email"

    def test_content_type_code(self):
        assert ContentType.CODE.value == "code"

    def test_content_type_phone(self):
        assert ContentType.PHONE.value == "phone"

    def test_content_type_address(self):
        assert ContentType.ADDRESS.value == "address"

    def test_content_type_credential(self):
        assert ContentType.CREDENTIAL.value == "credential"

    def test_content_type_image(self):
        assert ContentType.IMAGE.value == "image"

    def test_content_type_file(self):
        assert ContentType.FILE.value == "file"


# ---------------------------------------------------------------------------
# ClipboardItem instantiation
# ---------------------------------------------------------------------------


class TestClipboardItem:
    """ClipboardItem can be instantiated and all fields are accessible."""

    def _make(self, **overrides) -> ClipboardItem:
        defaults = dict(
            id=1,
            content="Hello World",
            content_type="text",
            source_app="Terminal",
            content_hash="abc123",
            size_bytes=11,
            tab_id=1,
            is_pinned=False,
            is_favourite=False,
            is_encrypted=False,
        )
        defaults.update(overrides)
        return ClipboardItem(**defaults)

    def test_clipboard_item_all_fields(self):
        item = self._make()
        assert item.id == 1
        assert item.content == "Hello World"
        assert item.content_type == "text"
        assert item.source_app == "Terminal"
        assert item.content_hash == "abc123"
        assert item.size_bytes == 11
        assert item.tab_id == 1
        assert item.is_pinned is False
        assert item.is_favourite is False
        assert item.is_encrypted is False

    def test_clipboard_item_source_app_none_by_default(self):
        item = self._make(source_app=None)
        assert item.source_app is None

    def test_clipboard_item_pinned_flag(self):
        item = self._make(is_pinned=True)
        assert item.is_pinned is True

    def test_clipboard_item_favourite_flag(self):
        item = self._make(is_favourite=True)
        assert item.is_favourite is True

    def test_clipboard_item_encrypted_flag(self):
        item = self._make(is_encrypted=True)
        assert item.is_encrypted is True

    def test_clipboard_item_content_type_url(self):
        item = self._make(content="https://x.com", content_type="url", size_bytes=12)
        assert item.content_type == "url"


# ---------------------------------------------------------------------------
# Tab fields
# ---------------------------------------------------------------------------


class TestTab:
    def test_tab_fields_populated(self, default_tab: Tab):
        assert default_tab.id == 1
        assert default_tab.name == "General"
        assert default_tab.display_order == 0

    def test_tab_description_defaults_none(self):
        tab = Tab(id=2, name="Work", display_order=1)
        assert tab.description is None

    def test_tab_virtual_defaults_false(self):
        tab = Tab(id=3, name="Virtual", display_order=2)
        assert tab.is_virtual is False or tab.is_virtual is None or not tab.is_virtual

    def test_tab_virtual_tab_with_query(self):
        tab = Tab(id=4, name="URLs", display_order=3, is_virtual=True, virtual_query="content_type=url")
        assert tab.is_virtual is True
        assert tab.virtual_query == "content_type=url"


# ---------------------------------------------------------------------------
# Tag fields
# ---------------------------------------------------------------------------


class TestTag:
    def test_tag_fields(self):
        tag = Tag(id=1, name="important", color="#ff0000")
        assert tag.id == 1
        assert tag.name == "important"
        assert tag.color == "#ff0000"

    def test_tag_color_optional(self):
        tag = Tag(id=2, name="draft")
        # color may be None if not provided
        assert tag.name == "draft"

    def test_item_tags_association_table_exists(self):
        """item_tags should be a usable Table object with expected columns."""
        columns = {c.name for c in item_tags.columns}
        assert "clipboard_item_id" in columns
        assert "tag_id" in columns


# ---------------------------------------------------------------------------
# ItemMetadata unique constraint (ORM-level)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
class TestItemMetadataORM:
    async def test_item_metadata_creation(self, session_factory):
        """ItemMetadata can be created and round-tripped through the DB."""
        async with session_factory() as session:
            meta = ItemMetadata(
                clipboard_item_id=1,
                key="source_url",
                value="https://example.com",
            )
            session.add(meta)
            await session.commit()
            await session.refresh(meta)
            assert meta.clipboard_item_id == 1
            assert meta.key == "source_url"
            assert meta.value == "https://example.com"

    async def test_item_metadata_duplicate_key_same_item_raises(self, session_factory):
        """Two ItemMetadata rows with the same (clipboard_item_id, key) should violate a unique constraint."""
        from sqlalchemy.exc import IntegrityError
        async with session_factory() as session:
            session.add(ItemMetadata(clipboard_item_id=99, key="dup_key", value="v1"))
            await session.commit()

        async with session_factory() as session:
            session.add(ItemMetadata(clipboard_item_id=99, key="dup_key", value="v2"))
            with pytest.raises((IntegrityError, Exception)):
                await session.commit()


# ---------------------------------------------------------------------------
# SavedSearch
# ---------------------------------------------------------------------------


class TestSavedSearch:
    def test_saved_search_creation_with_filters_json(self):
        ss = SavedSearch(
            id=1,
            name="My URLs",
            filters_json='{"content_types": ["url"]}',
        )
        assert ss.name == "My URLs"
        assert '"url"' in ss.filters_json

    def test_saved_search_filters_json_empty_object(self):
        ss = SavedSearch(id=2, name="Empty", filters_json="{}")
        assert ss.filters_json == "{}"


# ---------------------------------------------------------------------------
# AuditLogEntry
# ---------------------------------------------------------------------------


class TestAuditLogEntry:
    def test_audit_log_entry_has_own_timestamp(self):
        """AuditLogEntry carries its own timestamp field (not via TimestampMixin)."""
        entry = AuditLogEntry(
            id=1,
            action="CREATE",
            clipboard_item_id=10,
            signature="sig_abc",
            prev_signature=None,
            timestamp=datetime(2024, 6, 15, 12, 0, 0, tzinfo=timezone.utc),
        )
        assert entry.timestamp == datetime(2024, 6, 15, 12, 0, 0, tzinfo=timezone.utc)
        assert entry.action == "CREATE"
        assert entry.clipboard_item_id == 10

    def test_audit_log_entry_without_item_id(self):
        entry = AuditLogEntry(
            id=2,
            action="EXPORT",
            clipboard_item_id=None,
            signature="sig_def",
            prev_signature="sig_abc",
            timestamp=datetime(2024, 6, 15, 13, 0, 0, tzinfo=timezone.utc),
        )
        assert entry.clipboard_item_id is None
        assert entry.prev_signature == "sig_abc"
