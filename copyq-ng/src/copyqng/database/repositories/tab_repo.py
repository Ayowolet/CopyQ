"""Tab repository with helpers for virtual tabs and the default tab."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
import structlog

from copyqng.models.tab import Tab
from copyqng.database.repositories.base import BaseRepository

logger = structlog.get_logger(__name__)

_DEFAULT_TAB_NAME = "General"


class TabRepository(BaseRepository[Tab]):
    """Async repository for :class:`~copyqng.models.tab.Tab`.

    Extends the generic CRUD layer with tab-specific convenience methods.
    """

    model_class = Tab

    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        """Initialise with a session factory.

        Args:
            session_factory: ``async_sessionmaker`` bound to the app engine.
        """
        super().__init__(session_factory)

    # ------------------------------------------------------------------
    # Lookup
    # ------------------------------------------------------------------

    async def get_by_name(self, name: str) -> Tab | None:
        """Find a tab by its unique name.

        Args:
            name: The tab name to look up.

        Returns:
            The matching :class:`Tab`, or *None*.
        """
        async with self._session_factory() as session:
            result = await session.execute(
                select(Tab).where(Tab.name == name)
            )
            return result.scalar_one_or_none()

    # ------------------------------------------------------------------
    # Virtual tabs
    # ------------------------------------------------------------------

    async def get_virtual_tabs(self) -> list[Tab]:
        """Return every tab that is flagged as virtual.

        Returns:
            List of virtual tabs ordered by *display_order* ascending.
        """
        async with self._session_factory() as session:
            result = await session.execute(
                select(Tab)
                .where(Tab.is_virtual.is_(True))
                .order_by(Tab.display_order.asc())
            )
            return list(result.scalars().all())

    # ------------------------------------------------------------------
    # Bootstrap
    # ------------------------------------------------------------------

    async def ensure_default_tab(self) -> Tab:
        """Return the default "General" tab, creating it when absent.

        This is idempotent and safe to call on every application start.

        Returns:
            The existing or newly created *General* tab.
        """
        async with self._session_factory() as session:
            result = await session.execute(
                select(Tab).where(Tab.name == _DEFAULT_TAB_NAME)
            )
            tab = result.scalar_one_or_none()
            if tab is not None:
                return tab

            tab = Tab(name=_DEFAULT_TAB_NAME, display_order=0)
            session.add(tab)
            await session.commit()
            await session.refresh(tab)
            logger.info("default_tab_created", tab_id=tab.id)
            return tab
