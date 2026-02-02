"""Structured-logging configuration via *structlog*.

This module is the single entry-point for all logging setup.  Every other
module in the package obtains its logger exclusively through :func:`get_logger`.

Design decisions
----------------
* **JSON by default** — machine-parseable logs are the norm in production.
  Switch to ``ConsoleRenderer`` by setting ``LOGGING__FORMAT=console``.
* **stdlib integration** — Python's ``logging`` module is configured to route
  its output through structlog so that third-party libraries that still use
  ``logging.getLogger(...)`` produce consistently-formatted records.
* **Context variables** — :func:`structlog.contextvars.bind_contextvars` is
  available for attaching request-scoped (or task-scoped) metadata without
  threading it manually through every call-site.
"""

from __future__ import annotations

import logging
import sys
from typing import Any

import structlog
from structlog.stdlib import BoundLogger, add_log_level, add_logger_name

# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def configure_logging(settings: Any) -> None:
    """Wire up structlog and stdlib logging from a :class:`LoggingSettings`-like object.

    Parameters
    ----------
    settings:
        An object with at least two attributes:
        * ``level`` – a string such as ``"DEBUG"``, ``"INFO"``, etc.
        * ``format`` – either ``"json"`` or ``"console"``.

    This function is idempotent; calling it more than once with different
    settings will reconfigure both structlog and the root stdlib logger.
    """
    level_name: str = getattr(settings, "level", "INFO").upper()
    fmt: str = getattr(settings, "format", "json").lower()

    # ------------------------------------------------------------------
    # Shared processor chain
    # ------------------------------------------------------------------
    shared_processors: list[Any] = [
        # Attach context-variable bindings (e.g. request_id) automatically.
        structlog.contextvars.merge_contextvars,
        # Add ``level`` key to every event dict.
        add_log_level,
        # Add ``logger`` key to every event dict.
        add_logger_name,
        # ISO-8601 timestamp.
        structlog.processors.TimeStamper(fmt="iso"),
        # Render ``stack_info=True`` into the event dict.
        structlog.processors.StackInfoRenderer(),
        # Pretty-print exception info when present.
        structlog.processors.format_exc_info,
    ]

    # ------------------------------------------------------------------
    # Final renderer — chosen based on ``format``
    # ------------------------------------------------------------------
    if fmt == "json":
        final_renderer: Any = structlog.processors.JSONRenderer()
    else:
        final_renderer = structlog.dev.ConsoleRenderer(colors=sys.stderr.isatty())

    # ------------------------------------------------------------------
    # structlog configuration
    # ------------------------------------------------------------------
    structlog.configure(
        processors=shared_processors
        + [
            # Bridge to stdlib so that structlog loggers respect the root
            # logger's effective level and handlers.
            structlog.stdlib.ProcessorFormatter.wrap_for_formatter,
        ],
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.stdlib.BoundLogger,
        cache_logger_on_first_use=True,
    )

    # ------------------------------------------------------------------
    # stdlib root-logger configuration
    # ------------------------------------------------------------------
    # Build a formatter that re-runs the processor chain on records that
    # arrived via stdlib (third-party libraries).
    formatter = structlog.stdlib.ProcessorFormatter(
        processor=final_renderer,
        foreign_pre_chain=shared_processors,
    )

    handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(formatter)

    root_logger = logging.getLogger()
    root_logger.handlers.clear()
    root_logger.addHandler(handler)
    root_logger.setLevel(getattr(logging, level_name, logging.INFO))


def get_logger(name: str) -> BoundLogger:
    """Return a structlog :class:`BoundLogger` scoped to *name*.

    Parameters
    ----------
    name:
        Typically ``__name__`` of the calling module.  This value is
        surfaced as the ``logger`` key in every log record.

    Returns
    -------
    BoundLogger
        A fully-configured, bound structlog logger.
    """
    return structlog.get_logger(name)  # type: ignore[return-value]
