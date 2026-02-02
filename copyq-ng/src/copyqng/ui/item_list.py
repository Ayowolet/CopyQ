"""Clipboard item list view with list / grid mode toggle.

The widget wraps a QTableView (list mode) and a QListView (grid mode)
inside a QStackedWidget, backed by the model classes defined in
:mod:`copyqng.ui.item_models`.  A toolbar at the top provides an inline
search box, view-mode toggles, a sort menu, and a filter button.  Right-
clicking any item opens a context menu with Copy, Pin/Unpin, Favourite,
Edit, Tags, and Delete actions.
"""

from __future__ import annotations

from typing import Any

from PyQt6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QListView,
    QAbstractItemView,
    QHeaderView,
    QTableView,
    QStackedWidget,
    QToolBar,
    QAction,
    QSizePolicy,
    QLabel,
    QToolButton,
    QMenu,
    QLineEdit,
    QApplication,
)
from PyQt6.QtCore import Qt, QSortFilterProxyModel, pyqtSignal, QMimeData, QUrl, QPoint
from PyQt6.QtGui import QDrag, QIcon
import structlog

from copyqng.ui.item_models import ClipboardItemModel, ClipboardItemGridModel

logger = structlog.get_logger(__name__)

# Stack indices
_IDX_TABLE = 0
_IDX_GRID = 1


class _TableSortProxy(QSortFilterProxyModel):
    """Simple proxy that forwards sort requests to the underlying model."""

    def __init__(self, parent: Any = None) -> None:
        super().__init__(parent)
        self.setDynamicSortFilter(True)


class ItemListWidget(QWidget):
    """Main clipboard item viewer — switches between table and grid views.

    Signals
    -------
    item_selected(object)
        Emitted with the item dict whenever the selection changes.
    item_double_clicked(object)
        Emitted when the user double-clicks an item.
    item_deleted(int)
        Emitted with the item id after a Delete action.
    item_copied(str)
        Emitted with the text content after a Copy action.
    context_menu_requested(object, object)
        Emitted with (item_dict, QPoint) when a context menu is requested.
    """

    item_selected = pyqtSignal(object)
    item_double_clicked = pyqtSignal(object)
    item_deleted = pyqtSignal(int)
    item_copied = pyqtSignal(str)
    context_menu_requested = pyqtSignal(object, object)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._current_tab: str = "General"
        self._items: list[dict[str, Any]] = []
        self._mode: str = "list"  # "list" | "grid"

        # Model instances
        self._table_model: ClipboardItemModel | None = None
        self._grid_model: ClipboardItemGridModel | None = None

        # View instances
        self._table_view: QTableView | None = None
        self._grid_view: QListView | None = None
        self._stack: QStackedWidget | None = None

        # Toolbar widgets
        self._search_line: QLineEdit | None = None

        self._setup_ui()
        self._setup_drag_drop()
        logger.info("ItemListWidget initialised")

    # ------------------------------------------------------------------
    # layout
    # ------------------------------------------------------------------

    def _setup_ui(self) -> None:
        """Toolbar on top, QStackedWidget (table + grid) below."""
        root = QVBoxLayout(self)
        root.setContentsMargins(4, 4, 4, 4)
        root.setSpacing(4)

        # --- Toolbar ----------------------------------------------------
        toolbar = QToolBar(self)
        toolbar.setMovable(False)
        toolbar.setFloatable(False)

        # Search box
        self._search_line = QLineEdit(self)
        self._search_line.setPlaceholderText("Search items…")
        self._search_line.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self._search_line.textChanged.connect(self._on_search_changed)
        toolbar.addWidget(self._search_line)

        toolbar.addSeparator()

        # List / Grid toggle
        btn_list = QToolButton(self)
        btn_list.setText("List")
        btn_list.setToolTip("Switch to list view")
        btn_list.setCheckable(True)
        btn_list.setChecked(True)
        btn_list.setObjectName("btn_list")
        btn_list.clicked.connect(lambda: self.set_mode("list"))
        toolbar.addWidget(btn_list)

        btn_grid = QToolButton(self)
        btn_grid.setText("Grid")
        btn_grid.setToolTip("Switch to grid view")
        btn_grid.setCheckable(True)
        btn_grid.setChecked(False)
        btn_grid.setObjectName("btn_grid")
        btn_grid.clicked.connect(lambda: self.set_mode("grid"))
        toolbar.addWidget(btn_grid)

        # Keep references so we can update checked state
        self._btn_list = btn_list
        self._btn_grid = btn_grid

        toolbar.addSeparator()

        # Sort menu button
        btn_sort = QToolButton(self)
        btn_sort.setText("Sort")
        btn_sort.setToolTip("Choose sort order")
        btn_sort.setPopupMode(QToolButton.PopupMode.InstantPopup)
        sort_menu = QMenu(self)
        sort_menu.addAction("By Created (newest first)", lambda: self._sort_items("created_at", reverse=True))
        sort_menu.addAction("By Created (oldest first)", lambda: self._sort_items("created_at", reverse=False))
        sort_menu.addAction("By Source App", lambda: self._sort_items("source_app", reverse=False))
        sort_menu.addAction("By Size", lambda: self._sort_items("size", reverse=True))
        btn_sort.setMenu(sort_menu)
        toolbar.addWidget(btn_sort)

        # Filter button (placeholder – opens search dialog)
        btn_filter = QToolButton(self)
        btn_filter.setText("Filter")
        btn_filter.setToolTip("Open advanced filter")
        btn_filter.clicked.connect(self._on_filter_clicked)
        toolbar.addWidget(btn_filter)

        root.addWidget(toolbar)

        # --- Models -----------------------------------------------------
        self._table_model = ClipboardItemModel(self)
        self._grid_model = ClipboardItemGridModel(self)

        # --- Stacked widget containing both views -----------------------
        self._stack = QStackedWidget(self)

        # Table view (list mode)
        self._table_view = QTableView(self)
        self._table_view.setModel(self._table_model)
        self._table_view.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self._table_view.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self._table_view.setAlternatingRowColors(True)
        self._table_view.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self._table_view.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self._table_view.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self._table_view.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        self._table_view.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        self._table_view.horizontalHeader().setSectionResizeMode(5, QHeaderView.ResizeMode.ResizeToContents)
        self._table_view.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self._table_view.customContextMenuRequested.connect(self._on_context_menu)
        self._table_view.selectionModel().selectionChanged.connect(self._on_selection_changed)
        self._table_view.doubleClicked.connect(self._on_double_clicked)
        self._stack.addWidget(self._table_view)

        # Grid view (grid mode)
        self._grid_view = QListView(self)
        self._grid_view.setModel(self._grid_model)
        self._grid_view.setViewMode(QListView.ViewMode.IconMode)
        self._grid_view.setResizeMode(QListView.ResizeMode.Adjust)
        self._grid_view.setIconSize(self._grid_view.iconSize())
        self._grid_view.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self._grid_view.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self._grid_view.customContextMenuRequested.connect(self._on_context_menu)
        self._grid_view.selectionModel().selectionChanged.connect(self._on_selection_changed)
        self._grid_view.doubleClicked.connect(self._on_double_clicked)
        self._stack.addWidget(self._grid_view)

        root.addWidget(self._stack)

    # ------------------------------------------------------------------
    # public API
    # ------------------------------------------------------------------

    def set_mode(self, mode: str) -> None:
        """Switch between ``'list'`` and ``'grid'`` views.

        Parameters
        ----------
        mode
            ``"list"`` or ``"grid"``.
        """
        self._mode = mode
        if self._stack is None:
            return
        if mode == "list":
            self._stack.setCurrentIndex(_IDX_TABLE)
            if self._btn_list:
                self._btn_list.setChecked(True)
            if self._btn_grid:
                self._btn_grid.setChecked(False)
        else:
            self._stack.setCurrentIndex(_IDX_GRID)
            if self._btn_list:
                self._btn_list.setChecked(False)
            if self._btn_grid:
                self._btn_grid.setChecked(True)
        logger.debug("ItemListWidget.set_mode", mode=mode)

    def load_items(self, items: list[dict[str, Any]], tab_name: str = "General") -> None:
        """Populate both underlying models with *items*.

        Parameters
        ----------
        items
            List of item dicts (must contain at least ``id``, ``content``,
            ``content_type``).
        tab_name
            The tab these items belong to (stored for reference).
        """
        self._current_tab = tab_name
        self._items = list(items)
        if self._table_model:
            self._table_model.load(self._items)
        if self._grid_model:
            self._grid_model.load(self._items)
        logger.debug("ItemListWidget.load_items", tab=tab_name, count=len(items))

    def refresh(self) -> None:
        """Re-emit ``item_selected`` for the current selection."""
        item = self._get_selected_item()
        if item is not None:
            self.item_selected.emit(item)

    # ------------------------------------------------------------------
    # context menu
    # ------------------------------------------------------------------

    def _on_context_menu(self, pos: QPoint) -> None:
        """Build and show a right-click context menu."""
        item = self._get_selected_item()
        if item is None:
            return

        menu = QMenu(self)

        # Copy
        copy_action = QAction("Copy", self)
        copy_action.triggered.connect(lambda: self._action_copy(item))
        menu.addAction(copy_action)

        menu.addSeparator()

        # Pin / Unpin
        pinned = item.get("pinned", False)
        pin_action = QAction("Unpin" if pinned else "Pin", self)
        pin_action.triggered.connect(lambda: self._action_pin(item))
        menu.addAction(pin_action)

        # Favourite / Unfavourite
        fav = item.get("favourite", False)
        fav_action = QAction("Unfavourite" if fav else "Favourite", self)
        fav_action.triggered.connect(lambda: self._action_favourite(item))
        menu.addAction(fav_action)

        menu.addSeparator()

        # Edit
        edit_action = QAction("Edit…", self)
        edit_action.triggered.connect(lambda: self._action_edit(item))
        menu.addAction(edit_action)

        # Tags submenu
        tags_menu = QMenu("Tags", self)
        current_tags: list[str] = item.get("tags", [])
        for tag in current_tags:
            tag_action = QAction(f"  {tag}", self)
            tag_action.setEnabled(False)
            tags_menu.addAction(tag_action)
        if not current_tags:
            placeholder = QAction("(no tags)", self)
            placeholder.setEnabled(False)
            tags_menu.addAction(placeholder)
        tags_menu.addSeparator()
        add_tag_action = QAction("Add tag…", self)
        add_tag_action.triggered.connect(lambda: self._action_add_tag(item))
        tags_menu.addAction(add_tag_action)
        menu.addMenu(tags_menu)

        menu.addSeparator()

        # Delete
        delete_action = QAction("Delete", self)
        delete_action.triggered.connect(lambda: self._action_delete(item))
        menu.addAction(delete_action)

        # Show at the requesting widget's viewport position
        sender = self.sender()
        if sender is not None and hasattr(sender, "viewport"):
            menu.popup(sender.viewport().mapToGlobal(pos))
        else:
            menu.popup(self.mapToGlobal(pos))

        # Also emit signal for external listeners
        self.context_menu_requested.emit(item, pos)

    # ------------------------------------------------------------------
    # action implementations
    # ------------------------------------------------------------------

    def _action_copy(self, item: dict[str, Any]) -> None:
        """Copy item content to system clipboard and emit signal."""
        content = str(item.get("content", ""))
        clipboard = QApplication.clipboard()
        if clipboard:
            clipboard.setText(content)
        self.item_copied.emit(content)
        logger.debug("ItemListWidget: item copied", id=item.get("id"))

    def _action_pin(self, item: dict[str, Any]) -> None:
        """Toggle pin status (mutates the cached dict; caller should persist)."""
        item["pinned"] = not item.get("pinned", False)
        logger.debug("ItemListWidget: pin toggled", id=item.get("id"), pinned=item["pinned"])

    def _action_favourite(self, item: dict[str, Any]) -> None:
        """Toggle favourite status."""
        item["favourite"] = not item.get("favourite", False)
        logger.debug("ItemListWidget: favourite toggled", id=item.get("id"))

    def _action_edit(self, item: dict[str, Any]) -> None:
        """Placeholder: open an item-edit dialog (to be wired externally)."""
        logger.debug("ItemListWidget: edit requested", id=item.get("id"))

    def _action_add_tag(self, item: dict[str, Any]) -> None:
        """Placeholder: open tag-add dialog (to be wired externally)."""
        logger.debug("ItemListWidget: add-tag requested", id=item.get("id"))

    def _action_delete(self, item: dict[str, Any]) -> None:
        """Remove the item from both models and emit ``item_deleted``."""
        item_id: int = item.get("id", -1)
        self._items = [i for i in self._items if i.get("id") != item_id]
        if self._table_model:
            self._table_model.load(self._items)
        if self._grid_model:
            self._grid_model.load(self._items)
        self.item_deleted.emit(item_id)
        logger.info("ItemListWidget: item deleted", id=item_id)

    # ------------------------------------------------------------------
    # selection / double-click forwarding
    # ------------------------------------------------------------------

    def _on_selection_changed(self) -> None:
        """Emit ``item_selected`` when the user picks a different row."""
        item = self._get_selected_item()
        if item is not None:
            self.item_selected.emit(item)

    def _on_double_clicked(self, index: Any) -> None:
        """Emit ``item_double_clicked``."""
        item = self._get_selected_item()
        if item is not None:
            self.item_double_clicked.emit(item)

    # ------------------------------------------------------------------
    # search / sort / filter
    # ------------------------------------------------------------------

    def _on_search_changed(self, text: str) -> None:
        """Filter ``_items`` in memory by the search text and reload models."""
        lower = text.strip().lower()
        if not lower:
            filtered = self._items
        else:
            filtered = [
                i
                for i in self._items
                if lower in str(i.get("content", "")).lower()
                or lower in str(i.get("source_app", "")).lower()
                or any(lower in t.lower() for t in i.get("tags", []))
            ]
        if self._table_model:
            self._table_model.load(filtered)
        if self._grid_model:
            self._grid_model.load(filtered)
        logger.debug("ItemListWidget: search filter applied", query=text, results=len(filtered))

    def _sort_items(self, key: str, reverse: bool = True) -> None:
        """Sort the current item list by *key* and reload."""
        self._items.sort(key=lambda i: i.get(key) or "", reverse=reverse)
        # Re-apply current search filter before loading
        search_text = self._search_line.text() if self._search_line else ""
        self._on_search_changed(search_text)
        logger.debug("ItemListWidget: sorted", key=key, reverse=reverse)

    def _on_filter_clicked(self) -> None:
        """Placeholder: emit a signal or open SearchDialog externally."""
        logger.debug("ItemListWidget: filter button clicked (no-op placeholder)")

    # ------------------------------------------------------------------
    # drag-and-drop
    # ------------------------------------------------------------------

    def _setup_drag_drop(self) -> None:
        """Enable drag-and-drop on both views (reorder within the same tab)."""
        if self._table_view:
            self._table_view.setDragEnabled(True)
            self._table_view.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        if self._grid_view:
            self._grid_view.setDragEnabled(True)
            self._grid_view.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        logger.debug("ItemListWidget: drag-drop enabled")

    # ------------------------------------------------------------------
    # helpers
    # ------------------------------------------------------------------

    def _get_selected_item(self) -> dict[str, Any] | None:
        """Return the item dict for the currently selected row, or None."""
        if self._mode == "list" and self._table_view and self._table_model:
            idx = self._table_view.currentIndex()
            if idx.isValid():
                return self._table_model.item_at(idx.row())
        elif self._mode == "grid" and self._grid_view and self._grid_model:
            idx = self._grid_view.currentIndex()
            if idx.isValid():
                return self._grid_model.item_at(idx.row())
        return None
