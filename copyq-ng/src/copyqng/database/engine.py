"""Async SQLAlchemy engine factory and lifecycle helpers.

A single ``AsyncEngine`` instance is cached in module state so that the
rest of the application always shares the same connection pool.  Call
:func:`create_engine_instance` once at startup and :func:`dispose_engine`
at shutdown.
"""

from sqlalchemy.ext.asyncio import create_async_engine, AsyncEngine
from sqlalchemy.pool import StaticPool
import structlog

logger = structlog.get_logger(__name__)

_engine: AsyncEngine | None = None


def create_engine_instance(db_url: str, pool_size: int = 5, echo: bool = False) -> AsyncEngine:
    """Create and cache the async SQLAlchemy engine.

    For SQLite databases the engine is configured with a
    :class:`~sqlalchemy.pool.StaticPool` and
    ``check_same_thread=False`` so that the single underlying
    connection is safe to hand off between coroutines.

    Args:
        db_url:    Full SQLAlchemy database URL
                   (e.g. ``sqlite+aiosqlite:///path/to/db.db``).
        pool_size: Number of connections in the pool (ignored for SQLite).
        echo:      When *True* all SQL statements are logged by SQLAlchemy.

    Returns:
        The (possibly previously cached) :class:`AsyncEngine`.
    """
    global _engine
    if _engine is not None:
        return _engine

    connect_args: dict[str, object] = {}
    poolclass: type | None = None
    if "sqlite" in db_url:
        connect_args["check_same_thread"] = False
        poolclass = StaticPool

    kwargs: dict[str, object] = {
        "echo": echo,
        "connect_args": connect_args,
    }
    if poolclass:
        kwargs["poolclass"] = poolclass
    else:
        kwargs["pool_size"] = pool_size
        kwargs["pool_pre_ping"] = True

    _engine = create_async_engine(db_url, **kwargs)  # type: ignore[arg-type]
    logger.info("engine_created", url=db_url)
    return _engine


def get_engine() -> AsyncEngine:
    """Return the already-created engine or raise if uninitialised.

    Raises:
        RuntimeError: If :func:`create_engine_instance` has not been called.
    """
    if _engine is None:
        raise RuntimeError("Engine not initialised. Call create_engine_instance first.")
    return _engine


async def dispose_engine() -> None:
    """Dispose the cached engine and reset the module-level reference.

    Safe to call even when the engine has already been disposed or was
    never created.
    """
    global _engine
    if _engine:
        await _engine.dispose()
        _engine = None
        logger.info("engine_disposed")
