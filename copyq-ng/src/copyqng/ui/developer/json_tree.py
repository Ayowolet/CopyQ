"""Tree viewer for structured data (JSON, XML, YAML).

Parses the input, displays it as an expandable QTreeWidget, and shows
the raw text in a second tab.  A status label reports parse success or
the exact error.  Buttons for pretty-printing, validation, and copying
to the clipboard are provided at the bottom.
"""

from __future__ import annotations

import json
from typing import Any

from PyQt6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QTreeWidget,
    QTreeWidgetItem,
    QTabWidget,
    QPlainTextEdit,
    QHBoxLayout,
    QPushButton,
    QLabel,
    QApplication,
)
from PyQt6.QtCore import Qt
import structlog

logger = structlog.get_logger(__name__)

# Optional YAML support
try:
    import yaml as _yaml

    _YAML_AVAILABLE = True
except ImportError:  # pragma: no cover
    _YAML_AVAILABLE = False

# Optional XML support (stdlib)
import xml.etree.ElementTree as _ET


class DataTreeWidget(QWidget):
    """Parses JSON / YAML / XML and displays as an expandable tree.

    Call :py:meth:`load_data` with a raw string and an optional format hint.
    """

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._tree: QTreeWidget | None = None
        self._raw_edit: QPlainTextEdit | None = None
        self._status_label: QLabel | None = None
        self._raw_text: str = ""
        self._setup_ui()
        logger.info("DataTreeWidget initialised")

    # ------------------------------------------------------------------
    # layout
    # ------------------------------------------------------------------

    def _setup_ui(self) -> None:
        """Two-tab layout (Tree / Raw) with a button bar and status label."""
        root = QVBoxLayout(self)
        root.setContentsMargins(4, 4, 4, 4)
        root.setSpacing(6)

        # --- Tabbed area ------------------------------------------------
        tabs = QTabWidget(self)

        # Tab 0 – Tree view
        tree_widget = QWidget()
        tree_layout = QVBoxLayout(tree_widget)
        tree_layout.setContentsMargins(0, 0, 0, 0)
        self._tree = QTreeWidget(self)
        self._tree.setHeaderHidden(True)
        self._tree.setIndentation(20)
        tree_layout.addWidget(self._tree)
        tabs.addTab(tree_widget, "Tree")

        # Tab 1 – Raw text
        self._raw_edit = QPlainTextEdit(self)
        self._raw_edit.setReadOnly(True)
        tabs.addTab(self._raw_edit, "Raw")

        root.addWidget(tabs)

        # --- Button bar -------------------------------------------------
        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)
        btn_row.setContentsMargins(0, 0, 0, 0)

        btn_format = QPushButton("Format", self)
        btn_format.setToolTip("Pretty-print the data (JSON only)")
        btn_format.clicked.connect(self._on_format)
        btn_row.addWidget(btn_format)

        btn_validate = QPushButton("Validate", self)
        btn_validate.setToolTip("Re-validate the current data")
        btn_validate.clicked.connect(self._on_validate)
        btn_row.addWidget(btn_validate)

        btn_copy = QPushButton("Copy", self)
        btn_copy.setToolTip("Copy raw text to clipboard")
        btn_copy.clicked.connect(self._on_copy)
        btn_row.addWidget(btn_copy)

        btn_row.addStretch()
        root.addLayout(btn_row)

        # --- Status label -----------------------------------------------
        self._status_label = QLabel("No data loaded.", self)
        self._status_label.setObjectName("muted")
        root.addWidget(self._status_label)

    # ------------------------------------------------------------------
    # public API
    # ------------------------------------------------------------------

    def load_data(self, data: str, format: str = "auto") -> None:  # noqa: A002
        """Parse *data* and populate the tree.

        Parameters
        ----------
        data
            Raw text to parse.
        format
            ``"json"``, ``"yaml"``, ``"xml"``, or ``"auto"`` (default).
            Auto-detection tries JSON first, then YAML, then XML.
        """
        self._raw_text = data
        if self._raw_edit:
            self._raw_edit.setPlainText(data)

        resolved_format = format if format != "auto" else self._detect_format(data)

        try:
            parsed = self._parse(data, resolved_format)
            self._populate_tree(parsed)
            self._set_status(f"Valid {resolved_format.upper()}", success=True)
            logger.debug("DataTreeWidget: data loaded", format=resolved_format)
        except Exception as exc:  # noqa: BLE001
            self._set_status(f"Parse error ({resolved_format.upper()}): {exc}", success=False)
            logger.warning("DataTreeWidget: parse error", error=str(exc))

    # ------------------------------------------------------------------
    # tree population
    # ------------------------------------------------------------------

    def _populate_tree(self, data: Any, parent: QTreeWidgetItem | None = None) -> None:
        """Recursively populate the QTreeWidget from a parsed Python object.

        Parameters
        ----------
        data
            Parsed data: dict, list, or scalar.
        parent
            The parent QTreeWidgetItem.  ``None`` means we are at the root.
        """
        if self._tree is None:
            return

        if parent is None:
            self._tree.clear()
            # Wrap the root in a single "root" item so that dicts and lists
            # both display uniformly.
            root_item = QTreeWidgetItem(self._tree)
            if isinstance(data, dict):
                root_item.setText(0, "{…}")
            elif isinstance(data, list):
                root_item.setText(0, f"[…] ({len(data)} items)")
            else:
                root_item.setText(0, str(data))
            self._tree.setTopLevelItem(0, root_item)
            self._populate_tree(data, root_item)
            self._tree.expandAll()
            return

        if isinstance(data, dict):
            for key, value in data.items():
                child = QTreeWidgetItem(parent)
                if isinstance(value, (dict, list)):
                    label = "{…}" if isinstance(value, dict) else f"[…] ({len(value)} items)"
                    child.setText(0, f"{key}: {label}")
                    self._populate_tree(value, child)
                else:
                    child.setText(0, f"{key}: {_safe_repr(value)}")

        elif isinstance(data, list):
            for idx, value in enumerate(data):
                child = QTreeWidgetItem(parent)
                if isinstance(value, (dict, list)):
                    label = "{…}" if isinstance(value, dict) else f"[…] ({len(value)} items)"
                    child.setText(0, f"[{idx}]: {label}")
                    self._populate_tree(value, child)
                else:
                    child.setText(0, f"[{idx}]: {_safe_repr(value)}")
        else:
            # Scalar at root level (unusual but valid)
            child = QTreeWidgetItem(parent)
            child.setText(0, _safe_repr(data))

    # ------------------------------------------------------------------
    # parsing / formatting helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _detect_format(text: str) -> str:
        """Heuristic: return ``'json'``, ``'yaml'``, or ``'xml'``."""
        stripped = text.strip()
        if stripped.startswith(("{", "[")):
            return "json"
        if stripped.startswith("<"):
            return "xml"
        return "yaml"

    @staticmethod
    def _parse(text: str, fmt: str) -> Any:
        """Parse *text* according to *fmt*; raises on failure."""
        if fmt == "json":
            return json.loads(text)
        if fmt == "xml":
            root = _ET.fromstring(text)
            return _xml_to_dict(root)
        if fmt == "yaml":
            if not _YAML_AVAILABLE:
                raise ImportError("PyYAML is not installed")
            return _yaml.safe_load(text)
        raise ValueError(f"Unsupported format: {fmt}")

    @staticmethod
    def _format_json(raw: str) -> str:
        """Pretty-print JSON.

        Parameters
        ----------
        raw
            A JSON string.

        Returns
        -------
        str
            The same data with 2-space indentation.
        """
        return json.dumps(json.loads(raw), indent=2)

    # ------------------------------------------------------------------
    # button callbacks
    # ------------------------------------------------------------------

    def _on_format(self) -> None:
        """Pretty-print the raw text (JSON only) and reload."""
        try:
            pretty = self._format_json(self._raw_text)
            self.load_data(pretty, format="json")
        except (json.JSONDecodeError, ValueError) as exc:
            self._set_status(f"Format error: {exc}", success=False)

    def _on_validate(self) -> None:
        """Re-run parse on the current raw text."""
        if self._raw_edit:
            self._raw_text = self._raw_edit.toPlainText()
        self.load_data(self._raw_text)

    def _on_copy(self) -> None:
        """Copy the raw text to the system clipboard."""
        clipboard = QApplication.clipboard()
        if clipboard is not None:
            clipboard.setText(self._raw_text)
            self._set_status("Copied to clipboard.", success=True)
            logger.debug("DataTreeWidget: raw text copied")

    # ------------------------------------------------------------------
    # status label helper
    # ------------------------------------------------------------------

    def _set_status(self, message: str, success: bool = True) -> None:
        """Update the status label text and colour."""
        if self._status_label is None:
            return
        self._status_label.setText(message)
        self._status_label.setObjectName("success" if success else "error")
        # Force style re-evaluation
        self._status_label.style().unpolish(self._status_label)
        self._status_label.style().polish(self._status_label)


# ---------------------------------------------------------------------------
# module helpers
# ---------------------------------------------------------------------------


def _safe_repr(value: Any) -> str:
    """Return a human-friendly string for a scalar, quoting strings."""
    if isinstance(value, str):
        return f'"{value}"'
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)


def _xml_to_dict(element: _ET.Element) -> dict[str, Any]:
    """Recursively convert an ElementTree Element to a nested dict."""
    result: dict[str, Any] = {}
    # Attributes
    if element.attrib:
        result["@attributes"] = dict(element.attrib)
    # Text content
    if element.text and element.text.strip():
        result["#text"] = element.text.strip()
    # Children
    for child in element:
        child_data = _xml_to_dict(child)
        if child.tag in result:
            # Promote to list on duplicate tags
            existing = result[child.tag]
            if isinstance(existing, list):
                existing.append(child_data)
            else:
                result[child.tag] = [existing, child_data]
        else:
            result[child.tag] = child_data
    return result
