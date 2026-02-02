"""Database connection and session management.

This module provides:
- SQLAlchemy engine configuration
- Session factory with context managers
- Database initialization
- Connection pooling
- Async support (optional)
"""

import asyncio
from contextlib import contextmanager
from pathlib import Path
from typing import AsyncGenerator, Generator, Optional

from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import Engine
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from copyqng.config.settings import get_settings
from copyqng.storage.models import Base
from copyqng.utils.logger import get_logger

logger = get_logger(__name__)

# Global engine and session factory
_engine: Optional[Engine] = None
_session_factory: Optional[sessionmaker[Session]] = None
_async_engine: Optional[Engine] = None
_async_session_factory: Optional[async_sessionmaker[AsyncSession]] = None


def _enable_sqlite_foreign_keys(dbapi_conn: any, connection_record: any) -> None:
    """Enable foreign key constraints for SQLite.

    Args:
        dbapi_conn: Database API connection
        connection_record: Connection record
    """
    cursor = dbapi_conn.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


def _enable_sqlite_wal(dbapi_conn: any, connection_record: any) -> None:
    """Enable Write-Ahead Logging (WAL) mode for SQLite.

    WAL mode improves concurrency and performance.

    Args:
        dbapi_conn: Database API connection
        connection_record: Connection record
    """
    cursor = dbapi_conn.cursor()
    cursor.execute("PRAGMA journal_mode=WAL")
    cursor.close()


def get_database_url(settings: Optional[any] = None) -> str:
    """Get database URL from settings.

    Args:
        settings: Settings instance (defaults to global settings)

    Returns:
        SQLAlchemy database URL
    """
    if settings is None:
        settings = get_settings()

    db_path = settings.get_database_path()
    db_path.parent.mkdir(parents=True, exist_ok=True)

    return f"sqlite:///{db_path}"


def get_async_database_url(settings: Optional[any] = None) -> str:
    """Get async database URL from settings.

    Args:
        settings: Settings instance (defaults to global settings)

    Returns:
        Async SQLAlchemy database URL
    """
    if settings is None:
        settings = get_settings()

    db_path = settings.get_database_path()
    db_path.parent.mkdir(parents=True, exist_ok=True)

    return f"sqlite+aiosqlite:///{db_path}"


def get_engine(database_url: Optional[str] = None) -> Engine:
    """Get or create SQLAlchemy engine.

    Args:
        database_url: Database URL (defaults to settings)

    Returns:
        SQLAlchemy engine instance
    """
    global _engine

    if _engine is None:
        settings = get_settings()

        if database_url is None:
            database_url = get_database_url(settings)

        logger.info("creating_database_engine", url=database_url)

        # Create engine with connection pooling
        _engine = create_engine(
            database_url,
            echo=settings.debug,  # Log SQL queries in debug mode
            pool_pre_ping=True,  # Verify connections before using
            connect_args={"check_same_thread": False},  # Allow multi-threading for SQLite
        )

        # Enable SQLite foreign keys
        event.listen(_engine, "connect", _enable_sqlite_foreign_keys)

        # Enable WAL mode if configured
        if settings.enable_database_wal:
            event.listen(_engine, "connect", _enable_sqlite_wal)

    return _engine


def get_session_factory() -> sessionmaker[Session]:
    """Get or create session factory.

    Returns:
        SQLAlchemy session factory
    """
    global _session_factory

    if _session_factory is None:
        engine = get_engine()
        _session_factory = sessionmaker(
            bind=engine,
            autocommit=False,
            autoflush=False,
            expire_on_commit=False,
        )
        logger.info("session_factory_created")

    return _session_factory


@contextmanager
def get_session() -> Generator[Session, None, None]:
    """Context manager for database sessions.

    Yields:
        Database session

    Example:
        >>> with get_session() as session:
        ...     items = session.query(ClipboardItem).all()
    """
    factory = get_session_factory()
    session = factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


async def get_async_engine() -> Engine:
    """Get or create async SQLAlchemy engine.

    Returns:
        Async SQLAlchemy engine instance
    """
    global _async_engine

    if _async_engine is None:
        settings = get_settings()
        database_url = get_async_database_url(settings)

        logger.info("creating_async_database_engine", url=database_url)

        _async_engine = create_async_engine(
            database_url,
            echo=settings.debug,
            pool_pre_ping=True,
        )

    return _async_engine


async def get_async_session_factory() -> async_sessionmaker[AsyncSession]:
    """Get or create async session factory.

    Returns:
        Async SQLAlchemy session factory
    """
    global _async_session_factory

    if _async_session_factory is None:
        engine = await get_async_engine()
        _async_session_factory = async_sessionmaker(
            bind=engine,
            class_=AsyncSession,
            autocommit=False,
            autoflush=False,
            expire_on_commit=False,
        )
        logger.info("async_session_factory_created")

    return _async_session_factory


async def get_async_session() -> AsyncGenerator[AsyncSession, None]:
    """Async context manager for database sessions.

    Yields:
        Async database session

    Example:
        >>> async with get_async_session() as session:
        ...     result = await session.execute(select(ClipboardItem))
        ...     items = result.scalars().all()
    """
    factory = await get_async_session_factory()
    async with factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


def init_database(drop_all: bool = False) -> None:
    """Initialize database (create all tables).

    Args:
        drop_all: If True, drop all tables before creating (USE WITH CAUTION!)
    """
    engine = get_engine()

    if drop_all:
        logger.warning("dropping_all_database_tables")
        Base.metadata.drop_all(engine)

    logger.info("creating_database_tables")
    Base.metadata.create_all(engine)
    logger.info("database_initialized")


async def init_database_async(drop_all: bool = False) -> None:
    """Initialize database asynchronously.

    Args:
        drop_all: If True, drop all tables before creating (USE WITH CAUTION!)
    """
    engine = await get_async_engine()

    if drop_all:
        logger.warning("dropping_all_database_tables")
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.drop_all)

    logger.info("creating_database_tables")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    logger.info("database_initialized")


def close_engine() -> None:
    """Close database engine and cleanup connections."""
    global _engine, _session_factory

    if _engine is not None:
        logger.info("closing_database_engine")
        _engine.dispose()
        _engine = None
        _session_factory = None


async def close_async_engine() -> None:
    """Close async database engine and cleanup connections."""
    global _async_engine, _async_session_factory

    if _async_engine is not None:
        logger.info("closing_async_database_engine")
        await _async_engine.dispose()
        _async_engine = None
        _async_session_factory = None


def get_or_create_session() -> Session:
    """Get a new database session (non-context-manager version).

    Use this when you need manual session management.
    Remember to close the session when done!

    Returns:
        Database session
    """
    factory = get_session_factory()
    return factory()


def check_database_connection() -> bool:
    """Check if database connection is working.

    Returns:
        True if connection is successful, False otherwise
    """
    try:
        with get_session() as session:
            session.execute(text("SELECT 1"))
        return True
    except Exception as e:
        logger.error("database_connection_check_failed", error=str(e))
        return False
