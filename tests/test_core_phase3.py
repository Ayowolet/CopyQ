"""Basic tests for Phase 3 core logic.

This validates the core clipboard functionality works correctly.
Comprehensive tests will be added in Phase 9.
"""

import tempfile
from pathlib import Path

import pytest

from copyqng.config.settings import Settings
from copyqng.core import get_item_manager, get_tab_manager, create_monitor
from copyqng.storage.database import init_database
from copyqng.utils.content_detection import (
    ContentType,
    detect_content_types,
    is_sensitive_content,
    detect_language,
)


@pytest.fixture
def temp_db():
    """Create a temporary database for testing."""
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = Path(tmpdir) / "test.db"
        test_settings = Settings(database_path=db_path)
        init_database()
        yield db_path


def test_content_detection_url():
    """Test URL detection."""
    text = "Check out https://github.com/copyq-ng"
    types = detect_content_types(text)
    assert ContentType.URL in types


def test_content_detection_email():
    """Test email detection."""
    text = "Contact me at test@example.com"
    types = detect_content_types(text)
    assert ContentType.EMAIL in types


def test_content_detection_code():
    """Test code detection."""
    code = """
def hello_world():
    print("Hello, World!")
    return True
"""
    types = detect_content_types(code)
    assert ContentType.CODE in types


def test_sensitive_content_detection():
    """Test sensitive content detection."""
    # Credit card
    assert is_sensitive_content("4111 1111 1111 1111") is True

    # Password
    assert is_sensitive_content("password: secret123") is True

    # API key (fake test key)
    assert is_sensitive_content("api_key: FAKE_sk_test_1234567890abcdef") is True

    # Normal text
    assert is_sensitive_content("Hello, World!") is False


def test_language_detection():
    """Test programming language detection."""
    python_code = "def hello():\n    print('hi')"
    assert detect_language(python_code) == "python"

    js_code = "const hello = () => {\n    console.log('hi');\n};"
    assert detect_language(js_code) == "javascript"

    sql_query = "SELECT * FROM users WHERE id = 1;"
    assert detect_language(sql_query) == "sql"


def test_tab_manager(temp_db):
    """Test Tab manager operations."""
    manager = get_tab_manager()

    # List default tabs
    tabs = manager.list_tabs()
    assert len(tabs) >= 1  # At least default tab

    # Create new tab
    new_tab = manager.create_tab("test_tab", icon="code")
    assert new_tab.name == "test_tab"
    assert new_tab.icon == "code"

    # Get tab
    fetched = manager.get_tab_by_name("test_tab")
    assert fetched is not None
    assert fetched.name == "test_tab"

    # Set active tab
    success = manager.set_active_tab("test_tab")
    assert success is True

    active = manager.get_active_tab()
    assert active is not None
    assert active.name == "test_tab"


def test_item_manager_add(temp_db):
    """Test Item manager add operations."""
    tab_manager = get_tab_manager()
    item_manager = get_item_manager()

    # Create test tab
    tab = tab_manager.create_tab("items_test")

    # Add item
    data = {
        "text/plain": b"Hello, World!",
        "text/html": b"<p>Hello, World!</p>",
    }

    item = item_manager.add_item(data, tab_name=tab.name, source_app="pytest")
    assert item is not None
    assert item.source_app == "pytest"
    assert len(item.content_hash) == 64

    # Verify deduplication
    duplicate = item_manager.add_item(data, tab_name=tab.name)
    assert duplicate is None  # Should be skipped as duplicate


def test_item_manager_search(temp_db):
    """Test Item manager search."""
    tab_manager = get_tab_manager()
    item_manager = get_item_manager()

    tab = tab_manager.create_tab("search_test")

    # Add multiple items
    for i in range(5):
        data = {"text/plain": f"Test item {i}".encode()}
        item_manager.add_item(data, tab_name=tab.name)

    # Search items
    items = item_manager.list_items_by_tab(tab.name)
    assert len(items) == 5


def test_item_manager_pin_favorite(temp_db):
    """Test Item pin and favorite."""
    tab_manager = get_tab_manager()
    item_manager = get_item_manager()

    tab = tab_manager.create_tab("pin_test")
    data = {"text/plain": b"Pin me!"}

    item = item_manager.add_item(data, tab_name=tab.name)
    assert item is not None

    # Pin item
    pinned = item_manager.pin_item(item.id, True)
    assert pinned is True

    # Favorite item
    favorited = item_manager.favorite_item(item.id, True)
    assert favorited is True


def test_item_manager_tags(temp_db):
    """Test Item tagging."""
    tab_manager = get_tab_manager()
    item_manager = get_item_manager()

    tab = tab_manager.create_tab("tags_test")
    data = {"text/plain": b"Tagged item"}

    item = item_manager.add_item(data, tab_name=tab.name, auto_tag=False)
    assert item is not None

    # Add tags
    assert item_manager.add_tag(item.id, "important") is True
    assert item_manager.add_tag(item.id, "work") is True

    # Get tags
    tags = item_manager.get_item_tags(item.id)
    assert "important" in tags
    assert "work" in tags

    # Remove tag
    assert item_manager.remove_tag(item.id, "work") is True

    tags = item_manager.get_item_tags(item.id)
    assert "work" not in tags


def test_clipboard_monitor_creation():
    """Test ClipboardMonitor can be created."""
    changes = []

    def on_change(data, metadata):
        changes.append((data, metadata))

    monitor = create_monitor(on_change=on_change)
    assert monitor is not None
    assert monitor.is_monitoring is False

    # Start monitoring
    monitor.start()
    assert monitor.is_monitoring is True

    # Stop monitoring
    monitor.stop()
    assert monitor.is_monitoring is False


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
