"""Pytest configuration and fixtures for CopyQ-NG tests."""

import os
import tempfile
from pathlib import Path
from typing import Generator

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from copyqng.config.settings import Settings, get_settings
from copyqng.storage.database import Base, get_session_factory, init_database
from copyqng.storage.models import ClipboardItem, Tab


@pytest.fixture(scope="function")
def temp_dir() -> Generator[Path, None, None]:
    """Create a temporary directory for test files."""
    with tempfile.TemporaryDirectory() as tmpdir:
        yield Path(tmpdir)


@pytest.fixture(scope="function")
def test_settings(temp_dir: Path) -> Settings:
    """Create test settings with temporary paths."""
    # Set environment variables for test settings
    os.environ["COPYQNG_DATABASE_PATH"] = str(temp_dir / "test.db")
    os.environ["COPYQNG_EXTERNAL_DATA_PATH"] = str(temp_dir / "data")
    os.environ["COPYQNG_CONFIG_DIR"] = str(temp_dir / "config")
    os.environ["COPYQNG_LOG_LEVEL"] = "ERROR"  # Reduce log noise in tests

    # Force settings reload
    from copyqng.config import settings as settings_module

    if hasattr(settings_module, "_settings"):
        settings_module._settings = None

    settings = get_settings()

    yield settings

    # Cleanup
    if hasattr(settings_module, "_settings"):
        settings_module._settings = None


@pytest.fixture(scope="function")
def test_db(test_settings: Settings) -> Generator[Session, None, None]:
    """Create a test database with fresh schema for each test."""
    # Create engine with test database
    db_path = test_settings.get_database_path()
    db_path.parent.mkdir(parents=True, exist_ok=True)

    engine = create_engine(
        f"sqlite:///{db_path}",
        connect_args={"check_same_thread": False},
        echo=False,
    )

    # Create all tables
    Base.metadata.create_all(engine)

    # Create session factory
    SessionFactory = sessionmaker(bind=engine, expire_on_commit=False)

    # Provide session
    session = SessionFactory()

    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
        engine.dispose()


@pytest.fixture(scope="function")
def default_tab(test_db: Session) -> Tab:
    """Create a default tab for testing."""
    tab = Tab(
        name="test_default",
        icon="clipboard",
        max_items=200,
        store_items=True,
    )
    test_db.add(tab)
    test_db.commit()
    test_db.refresh(tab)
    return tab


@pytest.fixture(scope="function")
def sample_items(test_db: Session, default_tab: Tab) -> list[ClipboardItem]:
    """Create sample clipboard items for testing."""
    items = []

    for i in range(5):
        item = ClipboardItem(
            tab_id=default_tab.id,
            content_hash=f"hash_{i}",
            is_pinned=(i == 0),  # First item pinned
            is_favorite=(i == 1),  # Second item favorite
            source_app="pytest" if i < 3 else None,
        )
        test_db.add(item)
        items.append(item)

    test_db.commit()

    # Refresh all items
    for item in items:
        test_db.refresh(item)

    return items


@pytest.fixture(scope="function")
def isolated_managers(test_settings: Settings, test_db: Session):
    """Reset global manager instances for test isolation."""
    # Reset global instances
    from copyqng.core import item_manager as im_module
    from copyqng.core import tab_manager as tm_module
    from copyqng.storage import database as db_module

    # Store original values
    original_im = getattr(im_module, "_item_manager", None)
    original_tm = getattr(tm_module, "_tab_manager", None)
    original_factory = getattr(db_module, "_session_factory", None)

    # Clear global instances
    im_module._item_manager = None
    tm_module._tab_manager = None
    db_module._session_factory = None

    yield

    # Restore original values
    im_module._item_manager = original_im
    tm_module._tab_manager = original_tm
    db_module._session_factory = original_factory


@pytest.fixture
def sample_text_data() -> dict[str, bytes]:
    """Sample text data for clipboard items."""
    return {"text/plain": b"Sample clipboard text"}


@pytest.fixture
def sample_html_data() -> dict[str, bytes]:
    """Sample HTML data for clipboard items."""
    return {
        "text/plain": b"Sample text",
        "text/html": b"<p>Sample <strong>HTML</strong></p>",
    }


@pytest.fixture
def sample_code_data() -> dict[str, bytes]:
    """Sample code data for clipboard items."""
    code = '''
def hello_world():
    """Print hello world."""
    print("Hello, World!")
'''
    return {"text/plain": code.encode("utf-8")}
