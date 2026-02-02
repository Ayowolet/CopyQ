"""Auto theme detection (dark / light) based on the host operating system.

Strategy per platform
---------------------
macOS
    Query ``NSAppearance`` via ``ctypes`` / ``objc``.  Falls back to checking
    the ``AppleInterfaceStyle`` default.
Windows
    Read ``HKEY_CURRENT_USER\\Software\\Microsoft\\Windows\\CurrentVersion
    \\Themes\\Personalize`` ``AppsUseDarkMode`` registry value.
Linux
    Check the ``GTK_THEME`` environment variable or the
    ``org.freedesktop.appearance`` D-Bus property (best-effort).

If detection fails on any platform the function returns ``"light"`` as the
safe default.
"""

from __future__ import annotations

import sys
import platform
import structlog

logger = structlog.get_logger(__name__)


def detect_system_theme() -> str:
    """Return ``'dark'`` or ``'light'`` based on the OS dark-mode setting.

    Returns
    -------
    str
        One of the two literal strings ``"dark"`` or ``"light"``.
    """
    system = platform.system()

    if system == "Darwin":
        return _detect_macos()
    if system == "Windows":
        return _detect_windows()
    # Linux / other POSIX
    return _detect_linux()


# ---------------------------------------------------------------------------
# Platform-specific helpers
# ---------------------------------------------------------------------------


def _detect_macos() -> str:
    """Detect dark mode on macOS.

    Tries ``NSApp.effectiveAppearance`` first, then falls back to reading
    the ``AppleInterfaceStyle`` preference via ``subprocess``.
    """
    try:
        # Preferred: ask the running NSApplication (requires PyObjC or ctypes).
        # We use a subprocess call to ``defaults read`` as a portable fallback
        # that does not require pyobjc.
        import subprocess

        result = subprocess.run(
            ["defaults", "read", "NSGlobalDomain", "AppleInterfaceStyle"],
            capture_output=True,
            text=True,
            timeout=2,
        )
        if result.returncode == 0 and "Dark" in result.stdout:
            logger.debug("macOS theme detected as dark")
            return "dark"
        logger.debug("macOS theme detected as light")
        return "light"
    except Exception as exc:  # noqa: BLE001
        logger.warning("macOS theme detection failed, defaulting to light", error=str(exc))
        return "light"


def _detect_windows() -> str:
    """Detect dark mode on Windows via the registry.

    Reads ``AppsUseDarkMode`` under the Personalize key.  A value of ``1``
    indicates dark mode.
    """
    try:
        import winreg  # type: ignore[import]  # Windows-only

        key = winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize",
        )
        value, _ = winreg.QueryValueEx(key, "AppsUseDarkMode")
        winreg.CloseKey(key)
        if value == 1:
            logger.debug("Windows theme detected as dark")
            return "dark"
        logger.debug("Windows theme detected as light")
        return "light"
    except Exception as exc:  # noqa: BLE001
        logger.warning("Windows theme detection failed, defaulting to light", error=str(exc))
        return "light"


def _detect_linux() -> str:
    """Best-effort dark-mode detection on Linux / other POSIX systems.

    Checks (in order):
    1. ``GTK_THEME`` environment variable containing ``-Dark`` or ``dark``.
    2. ``XDG_SESSION_DESKTOP`` + D-Bus ``org.freedesktop.appearance`` (skipped
       if ``dbus`` module is unavailable).
    3. Falls back to ``"light"``.
    """
    import os

    gtk_theme: str = os.environ.get("GTK_THEME", "")
    if "dark" in gtk_theme.lower():
        logger.debug("Linux theme detected as dark via GTK_THEME")
        return "dark"

    # Try reading the colour-scheme preference via gsettings (GNOME)
    try:
        import subprocess

        result = subprocess.run(
            ["gsettings", "get", "org.gnome.desktop.interface", "color-scheme"],
            capture_output=True,
            text=True,
            timeout=2,
        )
        if result.returncode == 0 and "dark" in result.stdout.lower():
            logger.debug("Linux theme detected as dark via gsettings")
            return "dark"
    except Exception:  # noqa: BLE001
        pass  # gsettings not available — fall through

    logger.debug("Linux theme detection fell back to light")
    return "light"
