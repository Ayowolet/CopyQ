"""Tag repository with name-based lookup and upsert semantics."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
import structlog

from copyqng.models.tag import Tag
from copyqng.database.repositories.base import BaseRepository

logger = structlog.get_logger(__name__)


class TagRepository(BaseRepository[Tag]):
    """Async repository for :class:`~copyqng.models.tag.Tag`.

    Extends the generic CRUD layer with a name-based finder and an
    atomic get-or-create helper.
    """

    model_class = Tag

    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        """Initialise with a session factory.

        Args:
            session_factory: ``async_sessionmaker`` bound to the app engine.
        """
        super().__init__(session_factory)

    # ------------------------------------------------------------------
    # Lookup
    # ------------------------------------------------------------------

    async def get_by_name(self, name: str) -> Tag | None:
        """Find a tag by its unique name.

        Args:
            name: The tag name to look up.

        Returns:
            The matching :class:`Tag`, or *None*.
        """
        async with self._session_factory() as session:
            result = await session.execute(
                select(Tag).where(Tag.name == name)
            )
            return result.scalar_one_or_none()

    # ------------------------------------------------------------------
    # Upsert
    # ------------------------------------------------------------------

    async def get_or_create(self, name: str, color: str = "#3498db") -> Tag:
        """Return an existing tag with *name*, or create one.

        When a new tag is created it receives the supplied *color* as its
        default.  Existing tags are returned without modification.

        Args:
            name:  The desired tag name (will be unique in the DB).
            color: Hex colour string used only when a new tag is inserted.

        Returns:
            The existing or newly created :class:`Tag`.
        """
        async with self._session_factory() as session:
            result = await session.execute(
                select(Tag).where(Tag.name == name)
            )
            tag = result.scalar_one_or_none()
            if tag is not None:
                return tag

            tag = Tag(name=name, color=color)
            session.add(tag)
            await session.commit()
            await session.refresh(tag)
            logger.info("tag_created", tag_id=tag.id, name=name)
            return tag
