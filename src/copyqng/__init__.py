"""CopyQ-NG - Modern Python-based clipboard manager.

A next-generation clipboard manager with advanced features including:
- Smart clipboard monitoring and history
- Full-text search with filters
- Security features (encryption, auto-clear)
- Developer tools (syntax highlighting, formatters)
- Automation (shortcuts, triggers)
- Rich PyQt6 GUI

Sprint 1 Status: Foundation Phase Complete
"""

__version__ = "1.0.0"
__author__ = "CopyQ-NG Team"
__license__ = "GPL-3.0"

from copyqng.config.settings import Settings, get_settings, reload_settings
from copyqng.utils.logger import (
    bind_context,
    clear_context,
    configure_logging,
    get_logger,
    log_performance,
    unbind_context,
)

__all__ = [
    # Version info
    "__version__",
    "__author__",
    "__license__",
    # Settings
    "Settings",
    "get_settings",
    "reload_settings",
    # Logging
    "configure_logging",
    "get_logger",
    "bind_context",
    "unbind_context",
    "clear_context",
    "log_performance",
]
