"""Saved search management.

Persists user-defined searches via SQLAlchemy async sessions.  Every
public method is ``async`` and catches database errors, logging them
before re-raising so that callers always get a clear traceback.
"""
from __future__ import annotations

import json
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy import select, update, delete
from copyqng.models.metadata import SavedSearch
import structlog

logger = structlog.get_logger(__name__)


class SavedSearchManager:
    """CRUD operations for :class:`~copyqng.models.metadata.SavedSearch` rows.

    Attributes:
        _session_factory: An ``async_sessionmaker`` bound to the application
                          database engine.
    """

    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory: async_sessionmaker[AsyncSession] = session_factory

    # -----------------------------------------------------------------
    # Create
    # -----------------------------------------------------------------

    async def save(
        self,
        name: str,
        query: str,
        filters: dict | None = None,
    ) -> SavedSearch:
        """Persist a new saved search.

        Args:
            name:    Unique human-readable label.
            query:   The full-text query string.
            filters: Optional structured filter dict (will be JSON-serialised).

        Returns:
            The newly-created :class:`SavedSearch` ORM object (with its
            auto-generated ``id`` populated).

        Raises:
            Exception: Propagates any SQLAlchemy / DB error after logging.
        """
        filters_json: str | None = json.dumps(filters) if filters is not None else None

        async with self._session_factory() as session:
            try:
                saved_search = SavedSearch(
                    name=name,
                    query=query,
                    filters_json=filters_json,
                )
                session.add(saved_search)
                await session.commit()
                await session.refresh(saved_search)
                logger.info("saved_search_created", id=saved_search.id, name=name)
                return saved_search
            except Exception:
                await session.rollback()
                logger.exception("saved_search_create_failed", name=name)
                raise

    # -----------------------------------------------------------------
    # Read
    # -----------------------------------------------------------------

    async def get(self, id: int) -> SavedSearch | None:
        """Retrieve a saved search by primary key.

        Returns ``None`` when no row with the given *id* exists.
        """
        async with self._session_factory() as session:
            result = await session.execute(
                select(SavedSearch).where(SavedSearch.id == id)
            )
            row = result.scalar_one_or_none()
            if row is None:
                logger.debug("saved_search_not_found", id=id)
            return row

    async def list_all(self) -> list[SavedSearch]:
        """Return all saved searches ordered by creation time descending."""
        async with self._session_factory() as session:
            result = await session.execute(
                select(SavedSearch).order_by(SavedSearch.created_at.desc())
            )
            rows: list[SavedSearch] = list(result.scalars().all())
            logger.debug("saved_search_list_all", count=len(rows))
            return rows

    async def get_by_name(self, name: str) -> SavedSearch | None:
        """Look up a saved search by its unique *name*.

        Returns ``None`` when no match exists.
        """
        async with self._session_factory() as session:
            result = await session.execute(
                select(SavedSearch).where(SavedSearch.name == name)
            )
            row = result.scalar_one_or_none()
            if row is None:
                logger.debug("saved_search_not_found_by_name", name=name)
            return row

    # -----------------------------------------------------------------
    # Update
    # -----------------------------------------------------------------

    async def update(
        self,
        id: int,
        query: str | None = None,
        filters: dict | None = None,
    ) -> SavedSearch | None:
        """Update an existing saved search.

        Only the fields that are explicitly passed (non-``None``) are changed.
        ``updated_at`` is refreshed automatically by the ORM column default.

        Returns:
            The updated :class:`SavedSearch`, or ``None`` when no row with
            the given *id* exists.
        """
        async with self._session_factory() as session:
            try:
                # Fetch first to confirm existence
                result = await session.execute(
                    select(SavedSearch).where(SavedSearch.id == id)
                )
                saved_search = result.scalar_one_or_none()
                if saved_search is None:
                    logger.debug("saved_search_update_not_found", id=id)
                    return None

                if query is not None:
                    saved_search.query = query
                if filters is not None:
                    saved_search.filters_json = json.dumps(filters)
                # updated_at is handled automatically by TimestampMixin's onupdate

                await session.commit()
                await session.refresh(saved_search)
                logger.info("saved_search_updated", id=id)
                return saved_search
            except Exception:
                await session.rollback()
                logger.exception("saved_search_update_failed", id=id)
                raise

    # -----------------------------------------------------------------
    # Delete
    # -----------------------------------------------------------------

    async def delete(self, id: int) -> bool:
        """Delete a saved search by primary key.

        Returns:
            ``True`` when a row was actually deleted; ``False`` when no row
            with the given *id* existed.
        """
        async with self._session_factory() as session:
            try:
                result = await session.execute(
                    delete(SavedSearch).where(SavedSearch.id == id)
                )
                await session.commit()
                deleted: bool = result.rowcount > 0
                if deleted:
                    logger.info("saved_search_deleted", id=id)
                else:
                    logger.debug("saved_search_delete_not_found", id=id)
                return deleted
            except Exception:
                await session.rollback()
                logger.exception("saved_search_delete_failed", id=id)
                raise
