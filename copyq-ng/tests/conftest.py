import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from copyqng.models.base import Base


@pytest_asyncio.fixture
async def async_engine():
    """In-memory SQLite async engine for tests."""
    engine = create_async_engine("sqlite+aiosqlite://", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield engine
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await engine.dispose()


@pytest_asyncio.fixture
async def session_factory(async_engine):
    """Return an async_sessionmaker bound to the test engine."""
    return async_sessionmaker(async_engine, class_=AsyncSession, expire_on_commit=False)


@pytest.fixture
def default_tab():
    """A Tab instance (not persisted) for use in tests."""
    from copyqng.models.tab import Tab
    return Tab(id=1, name="General", display_order=0)


@pytest.fixture
def sample_items():
    """A list of sample clipboard item dicts for factory use."""
    return [
        {"content": "Hello World", "content_type": "text", "content_hash": "abc123", "size_bytes": 11, "tab_id": 1},
        {"content": "https://example.com", "content_type": "url", "content_hash": "def456", "size_bytes": 19, "tab_id": 1},
        {"content": "user@example.com", "content_type": "email", "content_hash": "ghi789", "size_bytes": 16, "tab_id": 1},
        {"content": "def foo():\\n    return 42", "content_type": "code", "content_hash": "jkl012", "size_bytes": 24, "tab_id": 1},
    ]


@pytest.fixture
def security_settings():
    from copyqng.app.settings import SecuritySettings
    return SecuritySettings(encryption_enabled=True, vault_enabled=True, auto_clear_enabled=True)


@pytest.fixture
def tmp_path_str(tmp_path):
    return str(tmp_path)
