"""Async session factory builder."""

from sqlalchemy.ext.asyncio import AsyncSession, AsyncEngine, async_sessionmaker


def create_session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    """Return an :class:`~sqlalchemy.ext.asyncio.async_sessionmaker` bound to *engine*.

    ``expire_on_commit=False`` is set so that ORM-mapped attributes remain
    accessible after a ``commit()`` without an extra round-trip.

    Args:
        engine: The :class:`AsyncEngine` that sessions should be bound to.

    Returns:
        A callable that produces new :class:`AsyncSession` instances.
    """
    return async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
