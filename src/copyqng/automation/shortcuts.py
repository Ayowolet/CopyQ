"""Global keyboard shortcuts using pynput."""

import sys
from typing import Callable, Dict, Optional

from pynput import keyboard
from pynput.keyboard import Key, KeyCode

from copyqng.config.settings import get_settings
from copyqng.utils.logger import get_logger

logger = get_logger(__name__)


class ShortcutManager:
    """Manages global keyboard shortcuts."""

    def __init__(self) -> None:
        """Initialize shortcut manager."""
        self.settings = get_settings()
        self.shortcuts: Dict[str, Callable] = {}
        self.listener: Optional[keyboard.GlobalHotKeys] = None
        self._running = False

        logger.info("shortcut_manager_initialized")

    def register(self, hotkey: str, callback: Callable) -> None:
        """Register a keyboard shortcut.

        Args:
            hotkey: Hotkey string (e.g., "<cmd>+<shift>+v")
            callback: Function to call when hotkey is pressed
        """
        try:
            self.shortcuts[hotkey] = callback
            logger.info("shortcut_registered", hotkey=hotkey)
        except Exception as e:
            logger.error("shortcut_registration_failed", hotkey=hotkey, error=str(e))

    def unregister(self, hotkey: str) -> None:
        """Unregister a keyboard shortcut.

        Args:
            hotkey: Hotkey string
        """
        if hotkey in self.shortcuts:
            del self.shortcuts[hotkey]
            logger.info("shortcut_unregistered", hotkey=hotkey)

    def start(self) -> None:
        """Start listening for shortcuts."""
        if self._running:
            logger.warning("shortcut_listener_already_running")
            return

        try:
            # Create listener with registered shortcuts
            if self.shortcuts:
                self.listener = keyboard.GlobalHotKeys(self.shortcuts)
                self.listener.start()
                self._running = True
                logger.info("shortcut_listener_started", count=len(self.shortcuts))
            else:
                logger.warning("no_shortcuts_registered")

        except Exception as e:
            logger.error("shortcut_listener_start_failed", error=str(e), exc_info=True)

    def stop(self) -> None:
        """Stop listening for shortcuts."""
        if not self._running:
            return

        try:
            if self.listener:
                self.listener.stop()
                self.listener = None

            self._running = False
            logger.info("shortcut_listener_stopped")

        except Exception as e:
            logger.error("shortcut_listener_stop_failed", error=str(e), exc_info=True)

    def is_running(self) -> bool:
        """Check if listener is running.

        Returns:
            True if running, False otherwise
        """
        return self._running


# Global shortcut manager instance
_shortcut_manager: Optional[ShortcutManager] = None


def get_shortcut_manager() -> ShortcutManager:
    """Get global shortcut manager instance.

    Returns:
        ShortcutManager instance
    """
    global _shortcut_manager
    if _shortcut_manager is None:
        _shortcut_manager = ShortcutManager()
    return _shortcut_manager


def register_default_shortcuts(
    on_show_history: Callable,
    on_paste_item: Optional[Callable[[int], None]] = None,
) -> None:
    """Register default keyboard shortcuts.

    Args:
        on_show_history: Callback to show clipboard history
        on_paste_item: Callback to paste item by index (1-9)
    """
    manager = get_shortcut_manager()

    # Platform-specific modifier key
    if sys.platform == "darwin":
        mod = "<cmd>"
    else:
        mod = "<ctrl>"

    # Show clipboard history
    manager.register(f"{mod}+<shift>+v", on_show_history)

    # Paste items 1-9
    if on_paste_item:
        for i in range(1, 10):
            hotkey = f"{mod}+<shift>+{i}"
            # Use closure to capture the index
            manager.register(hotkey, lambda idx=i: on_paste_item(idx))

    logger.info("default_shortcuts_registered")
