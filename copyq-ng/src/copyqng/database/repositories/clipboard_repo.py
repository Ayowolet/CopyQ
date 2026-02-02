"""Clipboard-item repository with domain-specific query helpers."""

from __future__ import annotations

from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
import structlog

from copyqng.models.clipboard_item import ClipboardItem
from copyqng.models.tag import item_tags
from copyqng.database.repositories.base import BaseRepository

logger = structlog.get_logger(__name__)


class ClipboardRepository(BaseRepository[ClipboardItem]):
    """Async repository for :class:`~copyqng.models.clipboard_item.ClipboardItem`.

    Inherits generic CRUD from :class:`BaseRepository` and adds
    clipboard-specific finders and an aggregate statistics method.
    """

    model_class = ClipboardItem

    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        """Initialise with a session factory.

        Args:
            session_factory: ``async_sessionmaker`` bound to the app engine.
        """
        super().__init__(session_factory)

    # ------------------------------------------------------------------
    # Lookup helpers
    # ------------------------------------------------------------------

    async def get_by_hash(self, content_hash: str) -> ClipboardItem | None:
        """Find a clipboard item by its content hash (SHA-256 hex).

        Args:
            content_hash: The hex-encoded SHA-256 digest to match.

        Returns:
            The matching :class:`ClipboardItem`, or *None*.
        """
        async with self._session_factory() as session:
            result = await session.execute(
                select(ClipboardItem).where(ClipboardItem.content_hash == content_hash)
            )
            return result.scalar_one_or_none()

    # ------------------------------------------------------------------
    # Filtered listings
    # ------------------------------------------------------------------

    async def get_by_tab(
        self, tab_id: int, limit: int = 100, offset: int = 0
    ) -> list[ClipboardItem]:
        """Return items belonging to a specific tab, newest first.

        Args:
            tab_id: Foreign key of the owning tab.
            limit:  Maximum rows to return.
            offset: Rows to skip.

        Returns:
            List of clipboard items (may be empty).
        """
        async with self._session_factory() as session:
            result = await session.execute(
                select(ClipboardItem)
                .where(ClipboardItem.tab_id == tab_id)
                .order_by(ClipboardItem.created_at.desc())
                .limit(limit)
                .offset(offset)
            )
            return list(result.scalars().all())

    async def get_by_tag(self, tag_id: int) -> list[ClipboardItem]:
        """Return all items that carry a given tag.

        The query joins through the ``item_tags`` association table.

        Args:
            tag_id: Primary key of the target :class:`~copyqng.models.tag.Tag`.

        Returns:
            List of matching clipboard items ordered by *id* descending.
        """
        async with self._session_factory() as session:
            result = await session.execute(
                select(ClipboardItem)
                .join(item_tags, ClipboardItem.id == item_tags.c.item_id)
                .where(item_tags.c.tag_id == tag_id)
                .order_by(ClipboardItem.id.desc())
            )
            return list(result.scalars().all())

    async def get_by_type(
        self, content_type: str, limit: int = 50
    ) -> list[ClipboardItem]:
        """Return the most recent items of a given content type.

        Args:
            content_type: One of the :class:`~copyqng.models.clipboard_item.ContentType`
                          string values (e.g. ``"url"``).
            limit:        Maximum rows to return.

        Returns:
            List of matching clipboard items ordered by *created_at* descending.
        """
        async with self._session_factory() as session:
            result = await session.execute(
                select(ClipboardItem)
                .where(ClipboardItem.content_type == content_type)
                .order_by(ClipboardItem.created_at.desc())
                .limit(limit)
            )
            return list(result.scalars().all())

    async def get_recent(self, limit: int = 20) -> list[ClipboardItem]:
        """Return the most recently created clipboard items across all tabs.

        Args:
            limit: Maximum number of items to return.

        Returns:
            List ordered by *created_at* descending.
        """
        async with self._session_factory() as session:
            result = await session.execute(
                select(ClipboardItem)
                .order_by(ClipboardItem.created_at.desc())
                .limit(limit)
            )
            return list(result.scalars().all())

    # ------------------------------------------------------------------
    # Search
    # ------------------------------------------------------------------

    async def search_by_content(self, query: str, limit: int = 50) -> list[ClipboardItem]:
        """Case-insensitive substring search over the *content* column.

        Uses SQL ``LIKE`` with ``%`` wildcards on both sides.  The
        ``func.lower()`` wrapper ensures case-insensitive matching on
        databases that do not do so by default (e.g. PostgreSQL).

        Args:
            query: The substring to search for.
            limit: Maximum rows to return.

        Returns:
            Matching items ordered by *created_at* descending.
        """
        pattern = f"%{query}%"
        async with self._session_factory() as session:
            result = await session.execute(
                select(ClipboardItem)
                .where(func.lower(ClipboardItem.content).like(func.lower(pattern)))
                .order_by(ClipboardItem.created_at.desc())
                .limit(limit)
            )
            return list(result.scalars().all())

    # ------------------------------------------------------------------
    # Aggregates
    # ------------------------------------------------------------------

    async def get_statistics(self) -> dict[str, object]:
        """Compute aggregate statistics over the entire clipboard.

        Returns:
            A dictionary with the following keys:

            * ``total_count`` – total number of clipboard items.
            * ``count_by_type`` – ``{content_type: count}`` mapping.
            * ``count_by_tab``  – ``{tab_id: count}`` mapping (tab_id as ``str``
              keys for JSON compatibility).
        """
        async with self._session_factory() as session:
            # total
            total_result = await session.execute(
                select(func.count()).select_from(ClipboardItem)
            )
            total_count: int = total_result.scalar() or 0  # type: ignore[assignment]

            # group by content_type
            type_result = await session.execute(
                select(ClipboardItem.content_type, func.count())
                .group_by(ClipboardItem.content_type)
            )
            count_by_type: dict[str, int] = {
                row[0]: row[1] for row in type_result.all()
            }

            # group by tab_id
            tab_result = await session.execute(
                select(ClipboardItem.tab_id, func.count())
                .group_by(ClipboardItem.tab_id)
            )
            count_by_tab: dict[str, int] = {
                str(row[0]): row[1] for row in tab_result.all()
            }

        logger.debug(
            "statistics_computed",
            total_count=total_count,
            types=len(count_by_type),
            tabs=len(count_by_tab),
        )

        return {
            "total_count": total_count,
            "count_by_type": count_by_type,
            "count_by_tab": count_by_tab,
        }
