"""Alembic environment — async engine edition.

This module is executed by every ``alembic`` CLI invocation.  It wires up
an :class:`~sqlalchemy.ext.asyncio.AsyncEngine` so that migrations run
against the same ``aiosqlite`` backend the rest of the application uses.

Both *online* (direct DB connection) and *offline* (SQL-script output) modes
are supported.
"""

from __future__ import annotations

import os
from pathlib import Path
from logging.config import fileConfig

from alembic import context
from sqlalchemy import create_engine
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy import pool

# ---------------------------------------------------------------------------
# Pull in the declarative Base so that ``target_metadata`` knows about every
# table the app defines.  The import must happen before context.configure().
# ---------------------------------------------------------------------------
from copyqng.models.base import Base  # noqa: E402

# ---------------------------------------------------------------------------
# Resolve the database URL.  Environment variable overrides the value
# written in ``alembic.ini``, and ``~`` in paths is expanded to the user
# home directory.
# ---------------------------------------------------------------------------
_ini_url: str = context.config.get_main_config_value("sqlalchemy.url")  # type: ignore[assignment]
_db_url: str = os.environ.get("ALEMBIC_DATABASE_URL", _ini_url)
# Expand home-directory shortcut so SQLite can find the file.
_db_url = str(Path(_db_url.replace("sqlite+aiosqlite:///", "")).expanduser())
_db_url = f"sqlite+aiosqlite:///{_db_url}"

target_metadata = Base.metadata

# ---------------------------------------------------------------------------
# Use the standard logging configuration from alembic.ini when it exists.
# ---------------------------------------------------------------------------
if context.config.file_config.has_section("loggers"):
    fileConfig(context.config.file_config)


# ---------------------------------------------------------------------------
# Offline mode – emit SQL text without a live connection
# ---------------------------------------------------------------------------

def run_migrations_offline() -> None:
    """Emit migration SQL to stdout without connecting to the database.

    This is useful for generating a plain-SQL migration script that can be
    reviewed or applied manually.
    """
    # For offline mode we need a *synchronous* URL; drop the ``+aiosqlite`` dialect.
    sync_url = _db_url.replace("+aiosqlite", "")

    context.configure(
        url=sync_url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


# ---------------------------------------------------------------------------
# Online mode – execute against a live async engine
# ---------------------------------------------------------------------------

def run_migrations_online() -> None:
    """Run migrations against a live database using an async engine.

    The function creates a synchronous engine wrapper via
    ``run_sync()`` on the async connection so that Alembic's
    (inherently synchronous) ``MigrationContext`` works without
    modification.
    """
    async_engine = create_async_engine(
        _db_url,
        poolclass=pool.StaticPool,
        connect_args={"check_same_thread": False},
    )

    import asyncio

    async def _run() -> None:
        async with async_engine.connect() as conn:
            await conn.run_sync(_do_run_migrations)
        await async_engine.dispose()

    def _do_run_migrations(sync_connection: object) -> None:
        context.configure(
            connection=sync_connection,  # type: ignore[arg-type]
            target_metadata=target_metadata,
        )
        with context.begin_transaction():
            context.run_migrations()

    # If an event loop is already running (e.g. inside pytest-asyncio) we
    # cannot call asyncio.run().  Fall back to nest_asyncio or a raw loop.
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        loop = None  # type: ignore[assignment]

    if loop and loop.is_running():
        # We are inside an already-running loop; schedule as a task.
        import nest_asyncio  # type: ignore[import]
        nest_asyncio.apply()
        loop.run_until_complete(_run())
    else:
        asyncio.run(_run())


# ---------------------------------------------------------------------------
# Entry point dispatched by Alembic
# ---------------------------------------------------------------------------

if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
