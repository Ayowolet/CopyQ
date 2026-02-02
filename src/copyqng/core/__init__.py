"""Core clipboard management functionality."""

from copyqng.core.clipboard_monitor import ClipboardMonitor, create_monitor
from copyqng.core.item_manager import ItemManager, get_item_manager
from copyqng.core.tab_manager import TabManager, get_tab_manager

__all__ = [
    "ClipboardMonitor",
    "create_monitor",
    "ItemManager",
    "get_item_manager",
    "TabManager",
    "get_tab_manager",
]
