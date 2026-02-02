"""Qt model classes that back the clipboard item list and grid views.

ClipboardItemModel  -- QAbstractTableModel for QTableView (list mode)
ClipboardItemGridModel -- QAbstractListModel  for QListView  (grid mode)
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from PyQt6.QtCore import Qt, QAbstractTableModel, QAbstractListModel, QModelIndex
from PyQt6.QtGui import QIcon, QPixmap, QPainter, QColor, QFont
import structlog

logger = structlog.get_logger(__name__)

# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------

_TYPE_ICON_MAP: dict[str, str] = {
    "text": "document",
    "image": "image",
    "url": "link",
    "code": "code",
    "file": "file",
    "html": "globe",
}


def _make_type_icon(content_type: str) -> QIcon:
    """Create a small, coloured square icon representing *content_type*.

    Falls back to a generic grey square when no known mapping exists.
    """
    size = 24
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)

    painter = QPainter(pixmap)
    colour_map: dict[str, QColor] = {
        "text": QColor("#89b4fa"),
        "image": QColor("#a6e3a1"),
        "url": QColor("#f9e2af"),
        "code": QColor("#f38ba8"),
        "file": QColor("#cba6f7"),
        "html": QColor("#fab387"),
    }
    colour = colour_map.get(content_type, QColor("#a6adc8"))
    painter.setBrush(colour)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.drawRoundedRect(2, 2, size - 4, size - 4, 4, 4)

    painter.setFont(QFont("Arial", 8, QFont.Weight.Bold))
    painter.setPen(QColor("#1e1e2e"))
    label = content_type[:4].upper()
    painter.drawText(pixmap.rect(), Qt.AlignmentFlag.AlignCenter, label)
    painter.end()
    return QIcon(pixmap)


def _human_size(num_bytes: int | None) -> str:
    """Return a human-readable size string, e.g. '1.2 KB'."""
    if num_bytes is None:
        return "—"
    for unit in ("B", "KB", "MB", "GB"):
        if abs(num_bytes) < 1024.0:
            return f"{num_bytes:.1f} {unit}"
        num_bytes = num_bytes / 1024.0  # type: ignore[assignment]
    return f"{num_bytes:.1f} TB"


def _truncate(text: str, limit: int = 80) -> str:
    """Return *text* truncated to *limit* chars with an ellipsis if needed."""
    text = text.replace("\n", " ").replace("\r", "")
    if len(text) > limit:
        return text[: limit - 1] + "\u2026"
    return text


def _format_dt(value: Any) -> str:
    """Pretty-print a datetime or ISO-string; return '—' on failure."""
    if value is None:
        return "—"
    if isinstance(value, datetime):
        return value.strftime("%Y-%m-%d %H:%M")
    try:
        return datetime.fromisoformat(str(value)).strftime("%Y-%m-%d %H:%M")
    except (ValueError, TypeError):
        return str(value)


# ---------------------------------------------------------------------------
# Table model  (list view)
# ---------------------------------------------------------------------------

# Column indices
_COL_NUM = 0
_COL_ICON = 1
_COL_PREVIEW = 2
_COL_SOURCE = 3
_COL_CREATED = 4
_COL_SIZE = 5
_HEADERS = ("#", "", "Preview", "Source App", "Created At", "Size")


class ClipboardItemModel(QAbstractTableModel):
    """Flat table model for the clipboard item list view.

    Each row corresponds to one ``item`` dict with at least the keys:
        id, content, content_type, source_app, created_at, size
    """

    def __init__(self, parent: Any = None) -> None:
        super().__init__(parent)
        self._items: list[dict[str, Any]] = []

    # ------------------------------------------------------------------
    # public API
    # ------------------------------------------------------------------

    def load(self, items: list[dict[str, Any]]) -> None:
        """Replace the entire dataset and notify views."""
        self.beginResetModel()
        self._items = list(items)
        self.endResetModel()
        logger.debug("ClipboardItemModel.load", count=len(self._items))

    def item_at(self, row: int) -> dict[str, Any] | None:
        """Return the raw item dict for *row*, or ``None`` if out of range."""
        if 0 <= row < len(self._items):
            return self._items[row]
        return None

    # ------------------------------------------------------------------
    # QAbstractTableModel interface
    # ------------------------------------------------------------------

    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:  # noqa: N802
        """Return the number of rows (items)."""
        if parent.isValid():
            return 0
        return len(self._items)

    def columnCount(self, parent: QModelIndex = QModelIndex()) -> int:  # noqa: N802
        """Return the number of columns (always 6)."""
        if parent.isValid():
            return 0
        return len(_HEADERS)

    def headerData(  # noqa: N802
        self,
        section: int,
        orientation: Qt.Orientation,
        role: int = Qt.ItemDataRole.DisplayRole,
    ) -> Any:
        """Return header strings for horizontal orientation."""
        if orientation == Qt.Orientation.Horizontal and role == Qt.ItemDataRole.DisplayRole:
            if 0 <= section < len(_HEADERS):
                return _HEADERS[section]
        return None

    def data(self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole) -> Any:  # noqa: N802
        """Return the data for *index* according to *role*."""
        if not index.isValid():
            return None

        row = index.row()
        col = index.column()

        if row < 0 or row >= len(self._items):
            return None

        item = self._items[row]

        # ---- DisplayRole ------------------------------------------------
        if role == Qt.ItemDataRole.DisplayRole:
            if col == _COL_NUM:
                return str(row + 1)
            if col == _COL_ICON:
                return None  # icon column has no text
            if col == _COL_PREVIEW:
                return _truncate(str(item.get("content", "")), 80)
            if col == _COL_SOURCE:
                return item.get("source_app", "Unknown")
            if col == _COL_CREATED:
                return _format_dt(item.get("created_at"))
            if col == _COL_SIZE:
                return _human_size(item.get("size"))

        # ---- DecorationRole (icon column) --------------------------------
        if role == Qt.ItemDataRole.DecorationRole:
            if col == _COL_ICON:
                return _make_type_icon(item.get("content_type", "text"))

        # ---- UserRole -- expose the raw dict for downstream consumers ---
        if role == Qt.ItemDataRole.UserRole:
            return item

        # ---- TextAlignmentRole -------------------------------------------
        if role == Qt.ItemDataRole.TextAlignmentRole:
            if col in (_COL_NUM, _COL_SIZE):
                return Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
            return Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter

        return None


# ---------------------------------------------------------------------------
# List model  (grid view)
# ---------------------------------------------------------------------------


class ClipboardItemGridModel(QAbstractListModel):
    """Flat list model used by the grid-style QListView.

    Each item exposes a short preview text and a coloured type icon.
    """

    def __init__(self, parent: Any = None) -> None:
        super().__init__(parent)
        self._items: list[dict[str, Any]] = []

    # ------------------------------------------------------------------
    # public API
    # ------------------------------------------------------------------

    def load(self, items: list[dict[str, Any]]) -> None:
        """Replace the entire dataset and notify views."""
        self.beginResetModel()
        self._items = list(items)
        self.endResetModel()
        logger.debug("ClipboardItemGridModel.load", count=len(self._items))

    def item_at(self, row: int) -> dict[str, Any] | None:
        """Return the raw item dict for *row*, or ``None`` if out of range."""
        if 0 <= row < len(self._items):
            return self._items[row]
        return None

    # ------------------------------------------------------------------
    # QAbstractListModel interface
    # ------------------------------------------------------------------

    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:  # noqa: N802
        """Return the number of items."""
        if parent.isValid():
            return 0
        return len(self._items)

    def data(self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole) -> Any:  # noqa: N802
        """Return data for *index* according to *role*.

        Roles handled:
            DisplayRole     -- short preview text (max 40 chars)
            DecorationRole  -- coloured type-icon QIcon
            UserRole        -- raw item dict
            ToolTipRole     -- full content preview (max 200 chars)
        """
        if not index.isValid():
            return None

        row = index.row()
        if row < 0 or row >= len(self._items):
            return None

        item = self._items[row]

        if role == Qt.ItemDataRole.DisplayRole:
            return _truncate(str(item.get("content", "")), 40)

        if role == Qt.ItemDataRole.DecorationRole:
            return _make_type_icon(item.get("content_type", "text"))

        if role == Qt.ItemDataRole.UserRole:
            return item

        if role == Qt.ItemDataRole.ToolTipRole:
            source = item.get("source_app", "Unknown")
            preview = _truncate(str(item.get("content", "")), 200)
            return f"[{item.get('content_type', 'text')}] from {source}\n{preview}"

        return None
