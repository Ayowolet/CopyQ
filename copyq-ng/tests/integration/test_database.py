"""Integration tests exercising the async repositories against an
in-memory SQLite database (fixtures provided by conftest)."""

import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession

from copyqng.models.tab import Tab
from copyqng.models.clipboard_item import ClipboardItem
from copyqng.models.tag import Tag
from copyqng.database.repositories.clipboard_repo import ClipboardRepository
from copyqng.database.repositories.tab_repo import TabRepository
from copyqng.database.repositories.tag_repo import TagRepository


# ---------------------------------------------------------------------------
# Repository fixtures bound to the per-test session_factory
# ---------------------------------------------------------------------------


@pytest_asyncio.fixture
async def tab_repo(session_factory) -> TabRepository:
    return TabRepository(session_factory)


@pytest_asyncio.fixture
async def clipboard_repo(session_factory) -> ClipboardRepository:
    return ClipboardRepository(session_factory)


@pytest_asyncio.fixture
async def tag_repo(session_factory) -> TagRepository:
    return TagRepository(session_factory)


# ---------------------------------------------------------------------------
# Helper: seed the default "General" tab so FK constraints pass
# ---------------------------------------------------------------------------


async def _ensure_general_tab(session_factory) -> Tab:
    async with session_factory() as session:
        tab = Tab(id=1, name="General", display_order=0)
        session.add(tab)
        await session.commit()
        return tab


# ===========================================================================
# Tab CRUD
# ===========================================================================


@pytest.mark.asyncio
class TestTabRepository:
    async def test_create_and_retrieve_tab(self, session_factory, tab_repo: TabRepository):
        tab = Tab(name="Work", display_order=1, description="Work stuff")
        created = await tab_repo.create(tab)
        assert created.id is not None

        fetched = await tab_repo.get_by_id(created.id)
        assert fetched is not None
        assert fetched.name == "Work"
        assert fetched.description == "Work stuff"

    async def test_tab_ensure_default(self, session_factory, tab_repo: TabRepository):
        """ensure_default creates a 'General' tab when none exists."""
        general = await tab_repo.ensure_default()
        assert general is not None
        assert general.name == "General"

        # Calling again should return the same tab (idempotent)
        general2 = await tab_repo.ensure_default()
        assert general2.id == general.id


# ===========================================================================
# ClipboardItem CRUD
# ===========================================================================


@pytest.mark.asyncio
class TestClipboardRepository:
    async def test_create_and_retrieve_clipboard_item(self, session_factory, clipboard_repo: ClipboardRepository, tab_repo: TabRepository):
        await tab_repo.ensure_default()
        item = ClipboardItem(
            content="Hello Integration",
            content_type="text",
            content_hash="hash_int_1",
            size_bytes=17,
            tab_id=1,
        )
        created = await clipboard_repo.create(item)
        assert created.id is not None

        fetched = await clipboard_repo.get_by_id(created.id)
        assert fetched is not None
        assert fetched.content == "Hello Integration"

    async def test_get_items_by_tab(self, session_factory, clipboard_repo: ClipboardRepository, tab_repo: TabRepository):
        await tab_repo.ensure_default()
        for i in range(3):
            await clipboard_repo.create(ClipboardItem(
                content=f"item_{i}",
                content_type="text",
                content_hash=f"h{i}",
                size_bytes=6,
                tab_id=1,
            ))
        items = await clipboard_repo.get_by_tab(tab_id=1)
        assert len(items) >= 3

    async def test_search_by_content(self, session_factory, clipboard_repo: ClipboardRepository, tab_repo: TabRepository):
        await tab_repo.ensure_default()
        await clipboard_repo.create(ClipboardItem(
            content="unique_searchable_token",
            content_type="text",
            content_hash="usearch",
            size_bytes=23,
            tab_id=1,
        ))
        results = await clipboard_repo.search(query="unique_searchable_token")
        assert len(results) >= 1
        assert results[0].content == "unique_searchable_token"

    async def test_delete_item(self, session_factory, clipboard_repo: ClipboardRepository, tab_repo: TabRepository):
        await tab_repo.ensure_default()
        item = await clipboard_repo.create(ClipboardItem(
            content="to_delete",
            content_type="text",
            content_hash="del_h",
            size_bytes=9,
            tab_id=1,
        ))
        await clipboard_repo.delete(item.id)
        fetched = await clipboard_repo.get_by_id(item.id)
        assert fetched is None

    async def test_get_statistics(self, session_factory, clipboard_repo: ClipboardRepository, tab_repo: TabRepository):
        await tab_repo.ensure_default()
        await clipboard_repo.create(ClipboardItem(
            content="stat_item",
            content_type="text",
            content_hash="stat_h",
            size_bytes=9,
            tab_id=1,
        ))
        stats = await clipboard_repo.get_statistics()
        assert isinstance(stats, dict)
        assert stats.get("total_items", 0) >= 1


# ===========================================================================
# Tag operations
# ===========================================================================


@pytest.mark.asyncio
class TestTagRepository:
    async def test_create_item_with_tags(self, session_factory, clipboard_repo: ClipboardRepository, tab_repo: TabRepository, tag_repo: TagRepository):
        await tab_repo.ensure_default()
        item = await clipboard_repo.create(ClipboardItem(
            content="tagged_item",
            content_type="text",
            content_hash="tag_h",
            size_bytes=11,
            tab_id=1,
        ))
        tag = await tag_repo.create(Tag(name="important", color="#ff0000"))
        await clipboard_repo.add_tag(item.id, tag.id)

        # Retrieve and verify the tag is attached
        fetched = await clipboard_repo.get_by_id(item.id)
        tag_names = [t.name for t in fetched.tags]
        assert "important" in tag_names

    async def test_get_or_create_tag(self, session_factory, tag_repo: TagRepository):
        tag1 = await tag_repo.get_or_create(name="reusable", color="#00ff00")
        tag2 = await tag_repo.get_or_create(name="reusable", color="#00ff00")
        assert tag1.id == tag2.id


# ===========================================================================
# Cascade behaviour
# ===========================================================================


@pytest.mark.asyncio
class TestCascadeDelete:
    async def test_item_cascade_delete_on_tab_delete(self, session_factory, tab_repo: TabRepository, clipboard_repo: ClipboardRepository):
        """Deleting a tab must cascade-delete its items."""
        tab = await tab_repo.create(Tab(name="Ephemeral", display_order=99))
        await clipboard_repo.create(ClipboardItem(
            content="will be deleted",
            content_type="text",
            content_hash="cascade_h",
            size_bytes=15,
            tab_id=tab.id,
        ))
        await tab_repo.delete(tab.id)

        # The item should be gone
        items = await clipboard_repo.get_by_tab(tab_id=tab.id)
        assert len(items) == 0
