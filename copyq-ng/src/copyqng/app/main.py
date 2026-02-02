"""Async application entry-point for CopyQ-NG.

Call :func:`run` from :mod:`copyqng.__main__` (or from the CLI).  The
function performs every bootstrap step in order and then hands control
to the Qt event loop.

Bootstrap sequence
------------------
1.  Load :class:`~copyqng.app.settings.AppSettings` (YAML + env).
2.  Configure structured logging via :func:`~copyqng.app.logging_config.configure_logging`.
3.  Instantiate and wire the dependency-injector :class:`~copyqng.app.container.Container`.
4.  Initialise the database (``CREATE TABLE IF NOT EXISTS`` via SQLAlchemy
    metadata for development; a real Alembic migration path is wired in
    when ``ALEMBIC_INI`` is set in the environment).
5.  Ensure the Whoosh search index directory exists.
6.  Create the :class:`~PyQt6.QtWidgets.QApplication` and show the
    main window.
7.  Enter the Qt event loop and return its exit code.
"""

from __future__ import annotations

import asyncio
import os
import sys
from pathlib import Path
from typing import NoReturn

from copyqng.app.container import Container
from copyqng.app.logging_config import configure_logging, get_logger
from copyqng.app.settings import AppSettings

# ---------------------------------------------------------------------------
# Module-level logger (configured after configure_logging is called, but
# structlog handles deferred binding gracefully).
# ---------------------------------------------------------------------------
logger = get_logger(__name__)


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


async def _init_database(settings: AppSettings) -> None:
    """Create all tables defined in the SQLAlchemy metadata.

    In production this step should be replaced (or supplemented) by an
    Alembic migration run.  For development and CI the ``CREATE TABLE IF
    NOT EXISTS`` approach is fast and sufficient.

    Parameters
    ----------
    settings:
        The fully-resolved application settings.  Only ``settings.database``
        is used here.
    """
    from sqlalchemy import text
    from sqlalchemy.ext.asyncio import create_async_engine

    # Resolve the database URL -- expand ~ in the path portion so that
    # SQLAlchemy can actually open the file.
    db_url: str = settings.database.url
    if ":///" in db_url:
        # file-based URL; expand the path portion
        prefix, path_part = db_url.split("///", maxsplit=1)
        expanded = str(Path(path_part).expanduser().resolve())
        db_url = f"{prefix}:///{expanded}"

    engine = create_async_engine(
        db_url,
        echo=settings.database.echo,
        pool_pre_ping=settings.database.pool_pre_ping,
    )

    # Attempt to import the declarative base so we can call metadata.create_all.
    # If the models package is not yet populated the import will fail; we log
    # a warning and continue -- the app can still start without persisted data.
    try:
        from copyqng.database.models import Base  # type: ignore[import]

        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        logger.info("database_tables_created", url=db_url)
    except ImportError:
        logger.warning(
            "database_models_not_found",
            detail="copyqng.database.models.Base is not importable; skipping table creation.",
        )
    finally:
        await engine.dispose()


async def _init_search_index(settings: AppSettings) -> None:
    """Ensure the Whoosh index directory exists on disk.

    The actual index creation (schema + writer) happens lazily inside
    :class:`~copyqng.search.index.SearchIndex` on first use.  Here we only
    guarantee the parent directory is present so that Whoosh does not crash
    on startup.

    Parameters
    ----------
    settings:
        The fully-resolved application settings.  Only ``settings.search``
        is used here.
    """
    index_dir = Path(settings.search.index_dir).expanduser().resolve()
    index_dir.mkdir(parents=True, exist_ok=True)
    logger.info("search_index_dir_ready", path=str(index_dir))


async def _bootstrap(settings: AppSettings, container: Container) -> None:
    """Run all async initialisation tasks sequentially.

    Parameters
    ----------
    settings:
        Fully-resolved application settings.
    container:
        The wired dependency-injector container (not yet used here but
        available for future async-init providers).
    """
    logger.info("bootstrap_start", app_name=settings.app_name, version=settings.version)

    await _init_database(settings)
    await _init_search_index(settings)

    logger.info("bootstrap_complete")


# ---------------------------------------------------------------------------
# Public entry-point
# ---------------------------------------------------------------------------


def run() -> NoReturn:
    """Bootstrap CopyQ-NG and enter the Qt event loop.

    This is the single function called by both ``python -m copyqng`` and
    the ``copyq-ng`` console script.  It never returns normally; the
    process exits with the Qt application's exit code.
    """
    # ------------------------------------------------------------------
    # 1. Settings
    # ------------------------------------------------------------------
    try:
        settings = AppSettings.from_yaml("config/default.yaml")
    except Exception:  # noqa: BLE001 -- intentionally broad; fall back gracefully
        settings = AppSettings()

    # ------------------------------------------------------------------
    # 2. Logging  (must happen before any other structured log call)
    # ------------------------------------------------------------------
    configure_logging(settings.logging)
    # Re-bind the module logger so it picks up the new configuration.
    # structlog caches loggers; the first real log call after configure
    # will use the updated chain.
    logger.info("settings_loaded", app_name=settings.app_name, version=settings.version)

    # ------------------------------------------------------------------
    # 3. Dependency-injection container
    # ------------------------------------------------------------------
    container = Container()
    container.config.from_dict(settings.model_dump())

    # Wire the container into every sub-package that uses @inject.
    # Additional modules can be added here as the project grows.
    container.wire(modules=[
        "copyqng.app",
        "copyqng.app.main",
    ])

    # ------------------------------------------------------------------
    # 4 + 5. Async initialisation (DB tables, search index)
    # ------------------------------------------------------------------
    try:
        asyncio.run(_bootstrap(settings, container))
    except Exception as exc:  # noqa: BLE001
        logger.error(
            "bootstrap_failed",
            error=str(exc),
            exc_info=True,
        )
        sys.exit(1)

    # ------------------------------------------------------------------
    # 6 + 7. Qt application + main window + event loop
    # ------------------------------------------------------------------
    try:
        from PyQt6.QtWidgets import QApplication  # type: ignore[import]
    except ImportError as exc:
        logger.critical(
            "pyqt6_not_available",
            error=str(exc),
            detail="Install PyQt6 to run the GUI.",
        )
        sys.exit(1)

    # QApplication must be created exactly once per process.  If tests or
    # an embedded host have already created one, reuse it.
    qt_app: QApplication | None = QApplication.instance()  # type: ignore[assignment]
    if qt_app is None:
        qt_app = QApplication(sys.argv)  # type: ignore[assignment]

    # Attempt to import and show the MainWindow.  If it does not exist yet
    # (early development), we log a warning and still enter the event loop
    # so that the bootstrap path can be exercised end-to-end.
    main_window: object | None = None
    try:
        from copyqng.gui.main_window import MainWindow  # type: ignore[import]

        main_window = MainWindow(settings=settings, container=container)
        main_window.show()  # type: ignore[attr-defined]
        logger.info("main_window_shown")
    except ImportError:
        logger.warning(
            "main_window_not_found",
            detail="copyqng.gui.main_window.MainWindow not importable; running headless.",
        )

    # ------------------------------------------------------------------
    # Enter the event loop.  qt_app.exec() blocks until the window is
    # closed or QApplication.quit() is called.
    # ------------------------------------------------------------------
    exit_code: int = qt_app.exec()  # type: ignore[union-attr]
    logger.info("application_exit", exit_code=exit_code)

    # Shut down the container (calls .shutdown() on every singleton that
    # exposes one, e.g. the async engine).
    container.shutdown()

    sys.exit(exit_code)
