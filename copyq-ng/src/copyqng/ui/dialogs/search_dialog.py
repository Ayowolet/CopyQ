"""Advanced search dialog with a full filter panel.

The dialog exposes:
    - A large query-text input.
    - Date-range filters (two QDateTimeEdit widgets).
    - Content-type check boxes (text, image, url, code, file, html).
    - Multi-select tag and source-app lists.
    - Sort-field / sort-order combos.
    - Favourites / Pinned quick-filter check boxes.
    - A "Save Search" button stub.

When the user clicks *Search* a :class:`SearchFilter` data object is built
from the current widget state and emitted via ``search_requested``.
"""

from __future__ import annotations

from typing import Any

from PyQt6.QtWidgets import (
    QDialog,
    QVBoxLayout,
    QHBoxLayout,
    QLineEdit,
    QPushButton,
    QGroupBox,
    QFormLayout,
    QCheckBox,
    QComboBox,
    QSpinBox,
    QDateTimeEdit,
    QListWidget,
    QListWidgetItem,
    QDialogButtonBox,
    QWidget,
    QLabel,
)
from PyQt6.QtCore import pyqtSignal, Qt, QDateTime
from PyQt6.QtGui import QKeySequence
import structlog

logger = structlog.get_logger(__name__)

# ---------------------------------------------------------------------------
# Lightweight SearchFilter data class (mirrors copyqng.search.filters)
# ---------------------------------------------------------------------------


class SearchFilter:
    """Plain data container that the rest of the app can interpret.

    Attributes are set by the dialog; callers should not need to
    instantiate this directly.
    """

    def __init__(self) -> None:
        self.query: str = ""
        self.date_from: QDateTime | None = None
        self.date_to: QDateTime | None = None
        self.content_types: list[str] = []
        self.tags: list[str] = []
        self.source_apps: list[str] = []
        self.sort_field: str = "created_at"
        self.sort_order: str = "desc"
        self.favourites_only: bool = False
        self.pinned_only: bool = False

    def __repr__(self) -> str:  # pragma: no cover
        return (
            f"SearchFilter(query={self.query!r}, types={self.content_types}, "
            f"tags={self.tags}, sort={self.sort_field}/{self.sort_order})"
        )


# ---------------------------------------------------------------------------
# Content-type constants
# ---------------------------------------------------------------------------

_CONTENT_TYPES = ["text", "image", "url", "code", "file", "html"]

# Sort-field / order options
_SORT_FIELDS = ["created_at", "source_app", "size", "content_type"]
_SORT_ORDERS = ["desc (newest first)", "asc (oldest first)"]


class SearchDialog(QDialog):
    """Full-featured search dialog.

    Signals
    -------
    search_requested(object)
        Emitted with a :class:`SearchFilter` instance when the user clicks
        *Search*.
    """

    search_requested = pyqtSignal(object)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Search")
        self.setMinimumSize(520, 620)

        # Widget references
        self._query_input: QLineEdit | None = None
        self._date_from: QDateTimeEdit | None = None
        self._date_to: QDateTimeEdit | None = None
        self._type_checks: dict[str, QCheckBox] = {}
        self._tags_list: QListWidget | None = None
        self._apps_list: QListWidget | None = None
        self._sort_field_combo: QComboBox | None = None
        self._sort_order_combo: QComboBox | None = None
        self._fav_check: QCheckBox | None = None
        self._pin_check: QCheckBox | None = None

        self._setup_ui()
        logger.info("SearchDialog opened")

    # ------------------------------------------------------------------
    # layout
    # ------------------------------------------------------------------

    def _setup_ui(self) -> None:
        """Build the full dialog layout."""
        root = QVBoxLayout(self)
        root.setContentsMargins(16, 16, 16, 16)
        root.setSpacing(10)

        # --- Query input ------------------------------------------------
        self._query_input = QLineEdit(self)
        self._query_input.setPlaceholderText("Type your search query…")
        self._query_input.returnPressed.connect(self._on_search)
        root.addWidget(self._query_input)

        # --- Filters group ----------------------------------------------
        filters_group = QGroupBox("Filters")
        filters_layout = QVBoxLayout()
        filters_layout.setContentsMargins(12, 12, 12, 12)
        filters_layout.setSpacing(8)

        # Date range
        date_form = QFormLayout()
        self._date_from = QDateTimeEdit(self)
        self._date_from.setCalendarPopup(True)
        self._date_from.setDateTime(QDateTime.currentDateTime().addDays(-30))
        date_form.addRow("From:", self._date_from)

        self._date_to = QDateTimeEdit(self)
        self._date_to.setCalendarPopup(True)
        self._date_to.setDateTime(QDateTime.currentDateTime())
        date_form.addRow("To:", self._date_to)

        filters_layout.addLayout(date_form)

        # Content types
        types_group = QGroupBox("Content Types")
        types_layout = QHBoxLayout()
        types_layout.setContentsMargins(8, 8, 8, 8)
        for ctype in _CONTENT_TYPES:
            cb = QCheckBox(ctype.capitalize())
            cb.setChecked(True)  # default: all selected
            self._type_checks[ctype] = cb
            types_layout.addWidget(cb)
        types_group.setLayout(types_layout)
        filters_layout.addWidget(types_group)

        # Tags and Source Apps side by side
        list_row = QHBoxLayout()
        list_row.setSpacing(12)

        # Tags
        tags_group = QGroupBox("Tags")
        tags_layout = QVBoxLayout()
        tags_layout.setContentsMargins(8, 8, 8, 8)
        self._tags_list = QListWidget(self)
        self._tags_list.setSelectionMode(QListWidget.SelectionMode.MultiSelection)
        self._tags_list.setMaximumHeight(100)
        tags_layout.addWidget(self._tags_list)
        tags_group.setLayout(tags_layout)
        list_row.addWidget(tags_group, stretch=1)

        # Source Apps
        apps_group = QGroupBox("Source Apps")
        apps_layout = QVBoxLayout()
        apps_layout.setContentsMargins(8, 8, 8, 8)
        self._apps_list = QListWidget(self)
        self._apps_list.setSelectionMode(QListWidget.SelectionMode.MultiSelection)
        self._apps_list.setMaximumHeight(100)
        apps_layout.addWidget(self._apps_list)
        apps_group.setLayout(apps_layout)
        list_row.addWidget(apps_group, stretch=1)

        filters_layout.addLayout(list_row)
        filters_group.setLayout(filters_layout)
        root.addWidget(filters_group)

        # --- Sort group -------------------------------------------------
        sort_group = QGroupBox("Sort")
        sort_form = QFormLayout()
        sort_form.setContentsMargins(12, 8, 12, 8)

        self._sort_field_combo = QComboBox(self)
        self._sort_field_combo.addItems(_SORT_FIELDS)
        sort_form.addRow("Field:", self._sort_field_combo)

        self._sort_order_combo = QComboBox(self)
        self._sort_order_combo.addItems(_SORT_ORDERS)
        sort_form.addRow("Order:", self._sort_order_combo)

        sort_group.setLayout(sort_form)
        root.addWidget(sort_group)

        # --- Quick filters (Fav / Pin) ----------------------------------
        quick_row = QHBoxLayout()
        quick_row.setSpacing(16)

        self._fav_check = QCheckBox("Favourites only")
        quick_row.addWidget(self._fav_check)

        self._pin_check = QCheckBox("Pinned only")
        quick_row.addWidget(self._pin_check)

        quick_row.addStretch()

        # "Save Search" button (stub)
        btn_save = QPushButton("Save Search…")
        btn_save.clicked.connect(self._on_save_search)
        quick_row.addWidget(btn_save)

        root.addLayout(quick_row)

        # --- Bottom buttons ---------------------------------------------
        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)
        btn_row.addStretch()

        btn_search = QPushButton("Search")
        btn_search.setDefault(True)
        btn_search.clicked.connect(self._on_search)
        btn_row.addWidget(btn_search)

        btn_clear = QPushButton("Clear")
        btn_clear.clicked.connect(self._on_clear)
        btn_row.addWidget(btn_clear)

        btn_cancel = QPushButton("Cancel")
        btn_cancel.clicked.connect(self.reject)
        btn_row.addWidget(btn_cancel)

        root.addLayout(btn_row)

    # ------------------------------------------------------------------
    # public API
    # ------------------------------------------------------------------

    def build_filter(self) -> SearchFilter:
        """Collect all widget states into a :class:`SearchFilter`."""
        f = SearchFilter()
        if self._query_input:
            f.query = self._query_input.text().strip()
        if self._date_from:
            f.date_from = self._date_from.dateTime()
        if self._date_to:
            f.date_to = self._date_to.dateTime()

        # Checked content types
        f.content_types = [
            ctype for ctype, cb in self._type_checks.items() if cb.isChecked()
        ]

        # Selected tags
        if self._tags_list:
            f.tags = [
                item.text()
                for item in self._tags_list.selectedItems()
            ]

        # Selected source apps
        if self._apps_list:
            f.source_apps = [
                item.text()
                for item in self._apps_list.selectedItems()
            ]

        # Sort
        if self._sort_field_combo:
            f.sort_field = self._sort_field_combo.currentText()
        if self._sort_order_combo:
            f.sort_order = "asc" if "asc" in self._sort_order_combo.currentText() else "desc"

        # Quick filters
        if self._fav_check:
            f.favourites_only = self._fav_check.isChecked()
        if self._pin_check:
            f.pinned_only = self._pin_check.isChecked()

        return f

    def populate_tags(self, tags: list[str]) -> None:
        """Fill the tags multi-select list with available tags.

        Parameters
        ----------
        tags
            List of tag name strings.
        """
        if self._tags_list is None:
            return
        self._tags_list.clear()
        for tag in tags:
            self._tags_list.addItem(QListWidgetItem(tag))
        logger.debug("SearchDialog: tags populated", count=len(tags))

    def populate_source_apps(self, apps: list[str]) -> None:
        """Fill the source-apps multi-select list.

        Parameters
        ----------
        apps
            List of source-application name strings.
        """
        if self._apps_list is None:
            return
        self._apps_list.clear()
        for app in apps:
            self._apps_list.addItem(QListWidgetItem(app))
        logger.debug("SearchDialog: source apps populated", count=len(apps))

    # ------------------------------------------------------------------
    # slot handlers
    # ------------------------------------------------------------------

    def _on_search(self) -> None:
        """Build the filter and emit ``search_requested``."""
        search_filter = self.build_filter()
        self.search_requested.emit(search_filter)
        logger.info("SearchDialog: search requested", query=search_filter.query)
        self.accept()

    def _on_clear(self) -> None:
        """Reset all widgets to their default state."""
        if self._query_input:
            self._query_input.clear()
        if self._date_from:
            self._date_from.setDateTime(QDateTime.currentDateTime().addDays(-30))
        if self._date_to:
            self._date_to.setDateTime(QDateTime.currentDateTime())
        for cb in self._type_checks.values():
            cb.setChecked(True)
        if self._tags_list:
            self._tags_list.clearSelection()
        if self._apps_list:
            self._apps_list.clearSelection()
        if self._sort_field_combo:
            self._sort_field_combo.setCurrentIndex(0)
        if self._sort_order_combo:
            self._sort_order_combo.setCurrentIndex(0)
        if self._fav_check:
            self._fav_check.setChecked(False)
        if self._pin_check:
            self._pin_check.setChecked(False)
        logger.debug("SearchDialog: filters cleared")

    def _on_save_search(self) -> None:
        """Stub: persist the current filter for later use."""
        logger.debug("SearchDialog: save-search clicked (stub)")
