"""Clipboard browser widget for displaying clipboard history."""

from typing import List, Optional

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QStandardItem, QStandardItemModel
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QHeaderView,
    QListView,
    QMenu,
    QVBoxLayout,
    QWidget,
)

import pyperclip

from copyqng.core.item_manager import get_item_manager
from copyqng.core.tab_manager import get_tab_manager
from copyqng.storage.models import ClipboardItem
from copyqng.storage.repositories import ItemRepository
from copyqng.utils.logger import get_logger

logger = get_logger(__name__)


class ClipboardBrowser(QWidget):
    """Widget for browsing clipboard history."""

    # Signals
    itemSelected = pyqtSignal(int)  # Emits item ID

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        """Initialize clipboard browser.

        Args:
            parent: Parent widget
        """
        super().__init__(parent)

        self.item_manager = get_item_manager()
        self.tab_manager = get_tab_manager()

        # UI components
        self.list_view: Optional[QListView] = None
        self.model: Optional[QStandardItemModel] = None

        self._setup_ui()
        self._load_items()

    def _setup_ui(self) -> None:
        """Set up the UI."""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        # List view
        self.list_view = QListView()
        self.list_view.setAlternatingRowColors(True)
        self.list_view.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.list_view.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)

        # Model
        self.model = QStandardItemModel()
        self.list_view.setModel(self.model)

        # Connect signals
        self.list_view.selectionModel().selectionChanged.connect(self._on_selection_changed)
        self.list_view.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.list_view.customContextMenuRequested.connect(self._show_context_menu)

        layout.addWidget(self.list_view)

    def _load_items(self) -> None:
        """Load items from database."""
        try:
            active_tab = self.tab_manager.get_active_tab()

            with ItemRepository() as repo:
                items = repo.list_by_tab(active_tab.id, limit=200)

                self.model.clear()

                for item in items:
                    # Get item data for preview
                    item_data = repo.get_item_data(item.id, "text/plain")

                    preview = ""
                    if item_data and "text/plain" in item_data:
                        text = item_data["text/plain"].decode("utf-8", errors="ignore")
                        # Single line preview
                        preview = text.replace("\n", " ")[:80]
                        if len(text) > 80:
                            preview += "..."

                    # Add flags
                    flags_str = ""
                    if item.is_pinned:
                        flags_str += "📌 "
                    if item.is_favorite:
                        flags_str += "⭐ "

                    display_text = f"{flags_str}{preview}"

                    # Create item
                    std_item = QStandardItem(display_text)
                    std_item.setData(item.id, Qt.ItemDataRole.UserRole)
                    std_item.setToolTip(preview)

                    self.model.appendRow(std_item)

                logger.debug("items_loaded", count=len(items))

        except Exception as e:
            logger.error("load_items_failed", error=str(e), exc_info=True)

    def _on_selection_changed(self) -> None:
        """Handle selection change."""
        selected_indexes = self.list_view.selectedIndexes()

        if selected_indexes:
            # Get first selected item
            index = selected_indexes[0]
            item_id = self.model.itemFromIndex(index).data(Qt.ItemDataRole.UserRole)

            if item_id:
                self.itemSelected.emit(item_id)

    def _show_context_menu(self, position) -> None:
        """Show context menu.

        Args:
            position: Menu position
        """
        if not self.list_view:
            return

        index = self.list_view.indexAt(position)

        if not index.isValid():
            return

        menu = QMenu(self)

        copy_action = menu.addAction("Copy")
        copy_action.triggered.connect(self.copy_selected)

        menu.addSeparator()

        pin_action = menu.addAction("Toggle Pin")
        pin_action.triggered.connect(self.toggle_pin_selected)

        favorite_action = menu.addAction("Toggle Favorite")
        favorite_action.triggered.connect(self.toggle_favorite_selected)

        menu.addSeparator()

        delete_action = menu.addAction("Delete")
        delete_action.triggered.connect(self.delete_selected)

        menu.exec(self.list_view.viewport().mapToGlobal(position))

    def copy_selected(self) -> None:
        """Copy selected item to clipboard."""
        try:
            item_id = self._get_selected_item_id()
            if not item_id:
                return

            with ItemRepository() as repo:
                item_data = repo.get_item_data(item_id, "text/plain")

                if item_data and "text/plain" in item_data:
                    text = item_data["text/plain"].decode("utf-8", errors="ignore")
                    pyperclip.copy(text)
                    logger.info("item_copied_to_clipboard", item_id=item_id)

        except Exception as e:
            logger.error("copy_failed", error=str(e), exc_info=True)

    def delete_selected(self) -> None:
        """Delete selected item."""
        try:
            item_id = self._get_selected_item_id()
            if not item_id:
                return

            success = self.item_manager.delete_item(item_id)

            if success:
                self.refresh()
                logger.info("item_deleted", item_id=item_id)

        except Exception as e:
            logger.error("delete_failed", error=str(e), exc_info=True)

    def toggle_pin_selected(self) -> None:
        """Toggle pin on selected item."""
        try:
            item_id = self._get_selected_item_id()
            if not item_id:
                return

            with ItemRepository() as repo:
                item = repo.get_by_id(item_id)
                if item:
                    new_state = not item.is_pinned
                    repo.update(item_id, is_pinned=new_state)
                    self.refresh()
                    logger.info("item_pin_toggled", item_id=item_id, pinned=new_state)

        except Exception as e:
            logger.error("toggle_pin_failed", error=str(e), exc_info=True)

    def toggle_favorite_selected(self) -> None:
        """Toggle favorite on selected item."""
        try:
            item_id = self._get_selected_item_id()
            if not item_id:
                return

            with ItemRepository() as repo:
                item = repo.get_by_id(item_id)
                if item:
                    new_state = not item.is_favorite
                    repo.update(item_id, is_favorite=new_state)
                    self.refresh()
                    logger.info("item_favorite_toggled", item_id=item_id, favorite=new_state)

        except Exception as e:
            logger.error("toggle_favorite_failed", error=str(e), exc_info=True)

    def _get_selected_item_id(self) -> Optional[int]:
        """Get selected item ID.

        Returns:
            Item ID or None
        """
        if not self.list_view:
            return None

        selected_indexes = self.list_view.selectedIndexes()

        if not selected_indexes:
            return None

        index = selected_indexes[0]
        return self.model.itemFromIndex(index).data(Qt.ItemDataRole.UserRole)

    def refresh(self) -> None:
        """Refresh the item list."""
        self._load_items()
