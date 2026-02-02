"""Basic tests for Phase 2 storage layer.

This is a simple validation test to ensure the storage layer is working correctly.
Comprehensive tests will be added in Phase 9.
"""

import tempfile
from pathlib import Path

import pytest

from copyqng.config.settings import Settings, get_settings
from copyqng.storage.database import get_session, init_database
from copyqng.storage.repositories import ItemRepository, TabRepository, TagRepository
from copyqng.storage.models import Tab, ClipboardItem


@pytest.fixture
def temp_db():
    """Create a temporary database for testing."""
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = Path(tmpdir) / "test.db"

        # Override settings for test
        test_settings = Settings(database_path=db_path)

        # Initialize database
        init_database()

        yield db_path

        # Cleanup is automatic with temp directory


def test_tab_repository_crud(temp_db):
    """Test Tab repository CRUD operations."""
    with TabRepository() as repo:
        # Create
        tab = repo.create(name="test_tab", icon="test_icon")
        assert tab.id is not None
        assert tab.name == "test_tab"
        assert tab.icon == "test_icon"

        # Read
        fetched = repo.get_by_id(tab.id)
        assert fetched is not None
        assert fetched.name == "test_tab"

        # List
        all_tabs = repo.list_all()
        assert len(all_tabs) >= 1

        # Update
        updated = repo.update(tab.id, icon="new_icon")
        assert updated is not None
        assert updated.icon == "new_icon"

        # Delete
        deleted = repo.delete(tab.id)
        assert deleted is True


def test_item_repository_create(temp_db):
    """Test ClipboardItem repository create."""
    with TabRepository() as tab_repo:
        tab = tab_repo.create(name="clipboard")

    with ItemRepository() as item_repo:
        # Create item with text data
        data = {
            "text/plain": b"Hello, World!",
            "text/html": b"<p>Hello, World!</p>",
        }

        item = item_repo.create(
            tab_id=tab.id,
            data=data,
            source_app="pytest",
        )

        assert item.id is not None
        assert item.tab_id == tab.id
        assert item.source_app == "pytest"
        assert len(item.content_hash) == 64  # SHA256 hash

        # Verify data was stored
        retrieved_data = item_repo.get_item_data(item.id)
        assert b"Hello, World!" in retrieved_data.values()


def test_tag_repository(temp_db):
    """Test Tag repository operations."""
    # Create tab and item first
    with TabRepository() as tab_repo:
        tab = tab_repo.create(name="test")

    with ItemRepository() as item_repo:
        item = item_repo.create(
            tab_id=tab.id,
            data={"text/plain": b"test"},
        )

    with TagRepository() as tag_repo:
        # Add tag
        tag = tag_repo.add_tag(item.id, "important")
        assert tag.tag == "important"

        # Get tags
        tags = tag_repo.get_item_tags(item.id)
        assert "important" in tags

        # Remove tag
        removed = tag_repo.remove_tag(item.id, "important")
        assert removed is True


def test_external_file_storage(temp_db):
    """Test external file storage for large items."""
    with TabRepository() as tab_repo:
        tab = tab_repo.create(name="large_items")

    with ItemRepository() as item_repo:
        # Create large data (>1024 bytes default threshold)
        large_data = b"x" * 2000
        data = {"text/plain": large_data}

        item = item_repo.create(tab_id=tab.id, data=data)

        # Verify external storage was used
        assert len(item.data) > 0
        data_item = item.data[0]
        assert data_item.is_external is True
        assert data_item.external_path is not None

        # Verify we can still retrieve the data
        retrieved = item_repo.get_item_data(item.id)
        assert retrieved["text/plain"] == large_data


def test_database_connection():
    """Test that database connection works."""
    from copyqng.storage.database import check_database_connection

    result = check_database_connection()
    assert result is True


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
