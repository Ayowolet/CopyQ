"""Logging infrastructure using structlog.

This module provides structured logging with:
- Console and JSON output formats
- Context binding for better traceability
- Performance timing decorators
- Log rotation and retention
"""

import functools
import logging
import sys
import time
from pathlib import Path
from typing import Any, Callable, Optional, TypeVar, cast

import structlog
from structlog.types import FilteringBoundLogger, Processor, WrappedLogger

# Type variable for decorators
F = TypeVar("F", bound=Callable[..., Any])


def configure_logging(
    log_level: str = "INFO",
    log_format: str = "console",
    log_file: Optional[Path] = None,
) -> None:
    """Configure structlog logging.

    Args:
        log_level: Logging level (DEBUG, INFO, WARNING, ERROR, CRITICAL)
        log_format: Output format ('console' or 'json')
        log_file: Optional file path for log output
    """
    # Convert string log level to logging constant
    numeric_level = getattr(logging, log_level.upper(), logging.INFO)

    # Configure standard library logging
    logging.basicConfig(
        format="%(message)s",
        stream=sys.stdout,
        level=numeric_level,
    )

    # Add file handler if specified
    if log_file:
        log_file.parent.mkdir(parents=True, exist_ok=True)
        file_handler = logging.FileHandler(log_file)
        file_handler.setLevel(numeric_level)
        logging.root.addHandler(file_handler)

    # Shared processors for all configurations
    shared_processors: list[Processor] = [
        structlog.contextvars.merge_contextvars,
        structlog.stdlib.add_log_level,
        structlog.stdlib.add_logger_name,
        structlog.stdlib.PositionalArgumentsFormatter(),
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.StackInfoRenderer(),
    ]

    # Format-specific processors
    if log_format == "json":
        processors: list[Processor] = shared_processors + [
            structlog.processors.format_exc_info,
            structlog.processors.JSONRenderer(),
        ]
    else:  # console format
        processors = shared_processors + [
            structlog.processors.format_exc_info,
            structlog.dev.ConsoleRenderer(
                colors=True,
                exception_formatter=structlog.dev.plain_traceback,
            ),
        ]

    # Configure structlog
    structlog.configure(
        processors=processors,
        wrapper_class=structlog.stdlib.BoundLogger,
        context_class=dict,
        logger_factory=structlog.stdlib.LoggerFactory(),
        cache_logger_on_first_use=True,
    )


def get_logger(name: Optional[str] = None) -> FilteringBoundLogger:
    """Get a logger instance.

    Args:
        name: Logger name (defaults to caller's module name)

    Returns:
        Structlog logger instance
    """
    if name is None:
        # Get caller's module name
        import inspect

        frame = inspect.currentframe()
        if frame and frame.f_back:
            name = frame.f_back.f_globals.get("__name__", "copyqng")
        else:
            name = "copyqng"

    return cast(FilteringBoundLogger, structlog.get_logger(name))


def bind_context(**kwargs: Any) -> None:
    """Bind context variables that will be included in all log entries.

    Args:
        **kwargs: Context key-value pairs

    Example:
        >>> bind_context(user_id="123", session_id="abc")
        >>> logger.info("user action")
        # Output will include user_id and session_id
    """
    structlog.contextvars.bind_contextvars(**kwargs)


def unbind_context(*keys: str) -> None:
    """Unbind context variables.

    Args:
        *keys: Context keys to unbind
    """
    structlog.contextvars.unbind_contextvars(*keys)


def clear_context() -> None:
    """Clear all context variables."""
    structlog.contextvars.clear_contextvars()


def log_performance(func: F) -> F:
    """Decorator to log function execution time.

    Args:
        func: Function to wrap

    Returns:
        Wrapped function

    Example:
        >>> @log_performance
        ... def slow_operation():
        ...     time.sleep(1)
    """
    logger = get_logger(func.__module__)

    @functools.wraps(func)
    def wrapper(*args: Any, **kwargs: Any) -> Any:
        start_time = time.perf_counter()
        try:
            result = func(*args, **kwargs)
            elapsed = time.perf_counter() - start_time
            logger.debug(
                "function_completed",
                function=func.__name__,
                duration_ms=round(elapsed * 1000, 2),
            )
            return result
        except Exception as e:
            elapsed = time.perf_counter() - start_time
            logger.error(
                "function_failed",
                function=func.__name__,
                duration_ms=round(elapsed * 1000, 2),
                error=str(e),
                exc_info=True,
            )
            raise

    return cast(F, wrapper)


def log_async_performance(func: F) -> F:
    """Decorator to log async function execution time.

    Args:
        func: Async function to wrap

    Returns:
        Wrapped async function

    Example:
        >>> @log_async_performance
        ... async def slow_async_operation():
        ...     await asyncio.sleep(1)
    """
    import asyncio

    logger = get_logger(func.__module__)

    @functools.wraps(func)
    async def wrapper(*args: Any, **kwargs: Any) -> Any:
        start_time = time.perf_counter()
        try:
            result = await func(*args, **kwargs)
            elapsed = time.perf_counter() - start_time
            logger.debug(
                "async_function_completed",
                function=func.__name__,
                duration_ms=round(elapsed * 1000, 2),
            )
            return result
        except Exception as e:
            elapsed = time.perf_counter() - start_time
            logger.error(
                "async_function_failed",
                function=func.__name__,
                duration_ms=round(elapsed * 1000, 2),
                error=str(e),
                exc_info=True,
            )
            raise

    return cast(F, wrapper)


class LogContext:
    """Context manager for temporary log context binding.

    Example:
        >>> with LogContext(request_id="123"):
        ...     logger.info("processing request")
        # request_id will only be in logs within the context
    """

    def __init__(self, **kwargs: Any) -> None:
        """Initialize context manager.

        Args:
            **kwargs: Context variables to bind
        """
        self.context = kwargs
        self.keys = list(kwargs.keys())

    def __enter__(self) -> "LogContext":
        """Enter context and bind variables."""
        bind_context(**self.context)
        return self

    def __exit__(self, *args: Any) -> None:
        """Exit context and unbind variables."""
        unbind_context(*self.keys)


def setup_file_logging(
    log_file: Path,
    max_bytes: int = 10 * 1024 * 1024,  # 10 MB
    backup_count: int = 5,
) -> None:
    """Set up rotating file logging.

    Args:
        log_file: Path to log file
        max_bytes: Maximum file size before rotation
        backup_count: Number of backup files to keep
    """
    from logging.handlers import RotatingFileHandler

    log_file.parent.mkdir(parents=True, exist_ok=True)

    handler = RotatingFileHandler(
        log_file,
        maxBytes=max_bytes,
        backupCount=backup_count,
    )
    handler.setLevel(logging.DEBUG)

    # Format for file logging (always JSON for easy parsing)
    formatter = logging.Formatter("%(message)s")
    handler.setFormatter(formatter)

    logging.root.addHandler(handler)


def log_exception(
    logger: FilteringBoundLogger,
    message: str,
    exc_info: bool = True,
    **context: Any,
) -> None:
    """Log an exception with context.

    Args:
        logger: Logger instance
        message: Log message
        exc_info: Include exception info
        **context: Additional context
    """
    logger.error(message, exc_info=exc_info, **context)


# Convenience functions for common logging patterns
def log_startup(logger: FilteringBoundLogger, **context: Any) -> None:
    """Log application startup.

    Args:
        logger: Logger instance
        **context: Startup context (version, config, etc.)
    """
    logger.info("application_started", **context)


def log_shutdown(logger: FilteringBoundLogger, **context: Any) -> None:
    """Log application shutdown.

    Args:
        logger: Logger instance
        **context: Shutdown context
    """
    logger.info("application_shutdown", **context)


def log_database_query(
    logger: FilteringBoundLogger,
    query: str,
    duration_ms: float,
    row_count: Optional[int] = None,
) -> None:
    """Log database query execution.

    Args:
        logger: Logger instance
        query: SQL query (first 100 chars)
        duration_ms: Query duration in milliseconds
        row_count: Number of rows returned
    """
    logger.debug(
        "database_query",
        query=query[:100],
        duration_ms=round(duration_ms, 2),
        row_count=row_count,
    )


def log_clipboard_event(
    logger: FilteringBoundLogger,
    event_type: str,
    **context: Any,
) -> None:
    """Log clipboard-related event.

    Args:
        logger: Logger instance
        event_type: Type of clipboard event
        **context: Event context
    """
    logger.info(f"clipboard_{event_type}", **context)


def log_user_action(
    logger: FilteringBoundLogger,
    action: str,
    **context: Any,
) -> None:
    """Log user action.

    Args:
        logger: Logger instance
        action: Action name
        **context: Action context
    """
    logger.info("user_action", action=action, **context)


# Initialize logging on module import with defaults
# This will be reconfigured when Settings are loaded
configure_logging(log_level="INFO", log_format="console")
