"""Tabbed navigation panel for CopyQ-NG.

Displays the user's tabs as a vertical QListWidget.  The bottom toolbar
exposes Add (+), Remove (-), and Rename buttons.  The built-in "General"
tab cannot be deleted.
"""

from __future__ import annotations

from PyQt6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QHBoxLayout,
    QInputDialog,
    QMessageBox,
)
from PyQt6.QtCore import pyqtSignal, Qt
import structlog

logger = structlog.get_logger(__name__)

_DEFAULT_TAB = "General"


class TabsWidget(QWidget):
    """Vertical tab-list panel with add / remove / rename controls.

    Signals
    -------
    tab_selected(str)
        Emitted whenever a different tab is clicked.
    tab_added(str)
        Emitted with the name of a newly created tab.
    tab_deleted(str)
        Emitted with the name of a tab that was just deleted.
    tab_renamed(str, str)
        Emitted with (old_name, new_name) after a successful rename.
    """

    tab_selected = pyqtSignal(str)
    tab_added = pyqtSignal(str)
    tab_deleted = pyqtSignal(str)
    tab_renamed = pyqtSignal(str, str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._list: QListWidget | None = None
        self._setup_ui()
        # Seed with the default tab
        self.add_tab(_DEFAULT_TAB)
        logger.info("TabsWidget initialised")

    # ------------------------------------------------------------------
    # layout
    # ------------------------------------------------------------------

    def _setup_ui(self) -> None:
        """Build the vertical layout: list on top, button row at the bottom."""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.setSpacing(4)

        # --- Tab list ---------------------------------------------------
        self._list = QListWidget(self)
        self._list.setDragDropMode(QListWidget.DragDropMode.InternalMove)
        self._list.setSelectionMode(QListWidget.SelectionMode.SingleSelection)
        self._list.itemClicked.connect(self._on_tab_selected)
        layout.addWidget(self._list)

        # --- Button row -------------------------------------------------
        btn_layout = QHBoxLayout()
        btn_layout.setSpacing(4)
        btn_layout.setContentsMargins(0, 0, 0, 0)

        self._btn_add = QPushButton("+", self)
        self._btn_add.setToolTip("Add new tab")
        self._btn_add.clicked.connect(self._on_add_clicked)

        self._btn_remove = QPushButton("-", self)
        self._btn_remove.setToolTip("Remove selected tab")
        self._btn_remove.clicked.connect(self._on_remove_clicked)

        self._btn_rename = QPushButton("R", self)
        self._btn_rename.setToolTip("Rename selected tab")
        self._btn_rename.clicked.connect(self._on_rename_clicked)

        btn_layout.addWidget(self._btn_add)
        btn_layout.addWidget(self._btn_remove)
        btn_layout.addWidget(self._btn_rename)
        btn_layout.addStretch()

        layout.addLayout(btn_layout)

    # ------------------------------------------------------------------
    # public API
    # ------------------------------------------------------------------

    def add_tab(self, name: str, is_virtual: bool = False) -> None:
        """Programmatically add a tab to the list.

        Parameters
        ----------
        name
            Display name for the tab.  Silently ignored if a tab with this
            name already exists.
        is_virtual
            When ``True`` the tab is marked as non-persistent (stored in item
            data).  Currently used only as metadata; no visual difference.
        """
        if self._list is None:
            return
        # Guard: no duplicates
        for row in range(self._list.count()):
            if self._list.item(row).text() == name:
                logger.debug("TabsWidget.add_tab: already exists", name=name)
                return

        item = QListWidgetItem(name)
        if is_virtual:
            item.setData(Qt.ItemDataRole.UserRole, {"virtual": True})
        self._list.addItem(item)
        logger.debug("TabsWidget.add_tab", name=name, virtual=is_virtual)

    def remove_tab(self, name: str) -> None:
        """Programmatically remove a tab by name.

        The "General" tab is protected and cannot be removed this way.
        """
        if name == _DEFAULT_TAB:
            logger.warning("Cannot remove the default tab", tab=name)
            return
        if self._list is None:
            return
        for row in range(self._list.count()):
            if self._list.item(row).text() == name:
                self._list.takeItem(row)
                logger.debug("TabsWidget.remove_tab", name=name)
                return

    def load_tabs(self, tab_names: list[str], current: str = "General") -> None:
        """Refresh the entire tab list and select *current*.

        Parameters
        ----------
        tab_names
            Ordered list of tab names to display.
        current
            The tab that should be selected after loading.
        """
        if self._list is None:
            return
        self._list.clear()
        for name in tab_names:
            self._list.addItem(QListWidgetItem(name))

        # Select current
        for row in range(self._list.count()):
            if self._list.item(row).text() == current:
                self._list.setCurrentRow(row)
                break
        else:
            # Fallback: select first item
            if self._list.count() > 0:
                self._list.setCurrentRow(0)

        logger.debug("TabsWidget.load_tabs", count=len(tab_names), current=current)

    # ------------------------------------------------------------------
    # slot handlers
    # ------------------------------------------------------------------

    def _on_tab_selected(self, item: QListWidgetItem) -> None:
        """Forward the selected tab name via the signal."""
        self.tab_selected.emit(item.text())

    def _on_add_clicked(self) -> None:
        """Prompt for a new tab name, validate, and emit ``tab_added``."""
        name, ok = QInputDialog.getText(self, "New Tab", "Enter tab name:")
        if not ok:
            return
        name = name.strip()
        if not name:
            QMessageBox.warning(self, "Invalid Name", "Tab name cannot be empty.")
            return
        # Uniqueness check
        if self._list is not None:
            for row in range(self._list.count()):
                if self._list.item(row).text() == name:
                    QMessageBox.warning(
                        self, "Duplicate", f'A tab named "{name}" already exists.'
                    )
                    return
        self.add_tab(name)
        self.tab_added.emit(name)
        logger.info("TabsWidget: new tab added", name=name)

    def _on_remove_clicked(self) -> None:
        """Confirm deletion of the selected tab and emit ``tab_deleted``."""
        if self._list is None:
            return
        item = self._list.currentItem()
        if item is None:
            QMessageBox.information(self, "No Selection", "Please select a tab first.")
            return
        name = item.text()
        if name == _DEFAULT_TAB:
            QMessageBox.warning(
                self, "Cannot Delete", f'The "{_DEFAULT_TAB}" tab cannot be deleted.'
            )
            return
        reply = QMessageBox.question(
            self,
            "Delete Tab",
            f'Are you sure you want to delete "{name}" and all its items?',
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply == QMessageBox.StandardButton.Yes:
            self.remove_tab(name)
            self.tab_deleted.emit(name)
            logger.info("TabsWidget: tab deleted", name=name)

    def _on_rename_clicked(self) -> None:
        """Prompt for a new name and emit ``tab_renamed``."""
        if self._list is None:
            return
        item = self._list.currentItem()
        if item is None:
            QMessageBox.information(self, "No Selection", "Please select a tab first.")
            return
        old_name = item.text()
        new_name, ok = QInputDialog.getText(
            self, "Rename Tab", "Enter new name:", text=old_name
        )
        if not ok:
            return
        new_name = new_name.strip()
        if not new_name:
            QMessageBox.warning(self, "Invalid Name", "Tab name cannot be empty.")
            return
        if new_name == old_name:
            return  # nothing changed
        # Uniqueness check
        for row in range(self._list.count()):
            if self._list.item(row).text() == new_name:
                QMessageBox.warning(
                    self, "Duplicate", f'A tab named "{new_name}" already exists.'
                )
                return
        item.setText(new_name)
        self.tab_renamed.emit(old_name, new_name)
        logger.info("TabsWidget: tab renamed", old=old_name, new=new_name)
