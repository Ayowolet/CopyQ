"""Global keyboard shortcut registration using pynput."""
from __future__ import annotations
from typing import Callable
import structlog

logger = structlog.get_logger(__name__)

# Type alias for shortcut handlers
ShortcutHandler = Callable[[], None]

# Global shortcut registry
_shortcuts: dict[str, ShortcutHandler] = {}
_listener: object | None = None  # pynput.keyboard.Listener


def register_shortcut(key_combo: str, handler: ShortcutHandler) -> None:
    """Register a global shortcut. key_combo format: 'ctrl+shift+v', 'ctrl+f', etc."""
    _shortcuts[key_combo.lower()] = handler
    logger.debug("shortcut_registered", combo=key_combo)


def unregister_shortcut(key_combo: str) -> None:
    """Remove a previously registered shortcut by key combination string."""
    _shortcuts.pop(key_combo.lower(), None)


def start_listener() -> None:
    """Start the pynput keyboard listener in a daemon thread."""
    from pynput.keyboard import Listener, Key, KeyCode
    global _listener

    _current_keys: set[str] = set()

    def _key_name(key: Key | KeyCode) -> str:
        if isinstance(key, Key):
            return key.name.lower()
        return str(key).lower() if key.char else ""

    def on_press(key: Key | KeyCode) -> None:
        name = _key_name(key)
        if name:
            _current_keys.add(name)
            combo = "+".join(sorted(_current_keys))
            if combo in _shortcuts:
                logger.debug("shortcut_triggered", combo=combo)
                _shortcuts[combo]()

    def on_release(key: Key | KeyCode) -> None:
        name = _key_name(key)
        _current_keys.discard(name)

    _listener = Listener(on_press=on_press, on_release=on_release)
    _listener.daemon = True  # type: ignore[attr-defined]
    _listener.start()
    logger.info("shortcut_listener_started")


def stop_listener() -> None:
    """Stop the pynput keyboard listener if running."""
    global _listener
    if _listener:
        _listener.stop()  # type: ignore[attr-defined]
        _listener = None
        logger.info("shortcut_listener_stopped")
