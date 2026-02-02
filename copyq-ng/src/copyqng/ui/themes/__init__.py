"""Theme management for CopyQ-NG.

Public API
----------
load_theme(theme)
    Return the full QSS stylesheet string for the requested theme name.
detect_system_theme()
    Return ``'dark'`` or ``'light'`` by querying the host OS.
"""

from __future__ import annotations

import os
import structlog

from copyqng.ui.themes.auto import detect_system_theme as _detect

logger = structlog.get_logger(__name__)

# Directory that contains dark.qss / light.qss next to this file.
_THEMES_DIR: str = os.path.dirname(os.path.abspath(__file__))


def detect_system_theme() -> str:
    """Return ``'dark'`` or ``'light'`` based on the OS dark-mode setting.

    Delegates to :mod:`copyqng.ui.themes.auto`.

    Returns
    -------
    str
        ``"dark"`` or ``"light"``.
    """
    return _detect()


def load_theme(theme: str) -> str:
    """Load the QSS stylesheet for the requested theme.

    Parameters
    ----------
    theme
        One of ``"dark"``, ``"light"``, or ``"auto"``.
        When ``"auto"`` is given the OS preference is queried first.

    Returns
    -------
    str
        The full QSS stylesheet as a single string.  Returns an empty
        string if the stylesheet file cannot be found.
    """
    if theme == "auto":
        theme = detect_system_theme()
        logger.debug("auto theme resolved", resolved=theme)

    if theme not in ("dark", "light"):
        logger.warning("unknown theme requested, falling back to light", theme=theme)
        theme = "light"

    qss_path = os.path.join(_THEMES_DIR, f"{theme}.qss")

    try:
        with open(qss_path, "r", encoding="utf-8") as fh:
            stylesheet = fh.read()
        logger.info("theme loaded", theme=theme, bytes=len(stylesheet))
        return stylesheet
    except FileNotFoundError:
        logger.error("theme stylesheet not found", path=qss_path)
        return ""
    except OSError as exc:
        logger.error("failed to read theme stylesheet", path=qss_path, error=str(exc))
        return ""
