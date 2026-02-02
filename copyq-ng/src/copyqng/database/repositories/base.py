"""Generic async base repository.

Every concrete repository inherits from :class:`BaseRepository` and only
needs to set the ``model_class`` class variable.  Each public method opens
its own :class:`~sqlalchemy.ext.asyncio.AsyncSession` via the injected
``async_sessionmaker`` so that callers never have to manage sessions
directly.
"""

from __future__ import annotations

from typing import Any, Generic, TypeVar, Type

from sqlalchemy import select, update as sa_update, delete as sa_delete
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
import structlog

logger = structlog.get_logger(__name__)

T = TypeVar("T")


class BaseRepository(Generic[T]):
    """Async CRUD repository parameterised over an ORM model type *T*.

    Attributes:
        model_class: The SQLAlchemy mapped class that this repository
                     operates on.  Must be set by every concrete subclass.
    """

    model_class: Type[T]  # concrete subclasses MUST override

    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        """Initialise the repository with a session factory.

        Args:
            session_factory: An ``async_sessionmaker`` that yields
                             :class:`AsyncSession` instances bound to the
                             application's engine.
        """
        self._session_factory = session_factory

    # ------------------------------------------------------------------
    # Read
    # ------------------------------------------------------------------

    async def get_by_id(self, id: int) -> T | None:
        """Fetch a single row by primary key, or *None* if absent.

        Args:
            id: Primary-key value to look up.

        Returns:
            The mapped instance, or *None*.
        """
        async with self._session_factory() as session:
            result = await session.execute(
                select(self.model_class).where(self.model_class.id == id)  # type: ignore[attr-defined]
            )
            return result.scalar_one_or_none()  # type: ignore[return-value]

    async def get_all(self, limit: int = 100, offset: int = 0) -> list[T]:
        """Return a paginated list of rows ordered by *id* descending.

        Args:
            limit:  Maximum number of rows to return.
            offset: Number of rows to skip before returning.

        Returns:
            A (possibly empty) list of mapped instances.
        """
        async with self._session_factory() as session:
            result = await session.execute(
                select(self.model_class)
                .order_by(self.model_class.id.desc())  # type: ignore[attr-defined]
                .limit(limit)
                .offset(offset)
            )
            return list(result.scalars().all())

    # ------------------------------------------------------------------
    # Write
    # ------------------------------------------------------------------

    async def create(self, instance: T) -> T:
        """Persist a new row and return it with server-generated fields populated.

        Args:
            instance: A transient ORM instance to insert.

        Returns:
            The same instance, now with its ``id`` (and any other
            server-side defaults) populated.
        """
        async with self._session_factory() as session:
            session.add(instance)
            await session.commit()
            await session.refresh(instance)  # type: ignore[arg-type]
            logger.debug(
                "created",
                model=self.model_class.__name__,  # type: ignore[attr-defined]
                id=getattr(instance, "id", None),
            )
            return instance

    async def update(self, id: int, **kwargs: Any) -> T | None:
        """Update a row identified by *id* with the given column values.

        Args:
            id:      Primary-key value of the row to update.
            **kwargs: Column-name/value pairs to set.

        Returns:
            The updated instance, or *None* if no row matched.
        """
        async with self._session_factory() as session:
            result = await session.execute(
                sa_update(self.model_class)  # type: ignore[arg-type]
                .where(self.model_class.id == id)  # type: ignore[attr-defined]
                .values(**kwargs)
                .returning(self.model_class)  # type: ignore[arg-type]
            )
            await session.commit()
            return result.scalars().first()  # type: ignore[return-value]

    # ------------------------------------------------------------------
    # Delete
    # ------------------------------------------------------------------

    async def delete(self, id: int) -> bool:
        """Delete a row by primary key.

        Args:
            id: Primary-key value of the row to remove.

        Returns:
            *True* if exactly one row was deleted, *False* otherwise.
        """
        async with self._session_factory() as session:
            result = await session.execute(
                sa_delete(self.model_class).where(self.model_class.id == id)  # type: ignore[attr-defined]
            )
            await session.commit()
            return result.rowcount > 0
