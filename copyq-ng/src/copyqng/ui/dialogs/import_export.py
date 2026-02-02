"""Import / Export dialog for clipboard data.

Supported formats
-----------------
JSON
    A JSON array of item objects.  Each object must have at least
    ``content`` and ``content_type``.
CSV
    A flat CSV with columns matching the item dict keys.
CopyQ SQLite
    The legacy CopyQ clipboard database (``copyq.db``).

The dialog presents separate *Export* and *Import* groups.  Each group
lets the user select a format and a target / source file path.  A
progress bar (initially hidden) tracks long-running operations.
"""

from __future__ import annotations

import json
import csv
import os
import sqlite3
from typing import Any

from PyQt6.QtWidgets import (
    QDialog,
    QVBoxLayout,
    QGroupBox,
    QHBoxLayout,
    QPushButton,
    QLabel,
    QComboBox,
    QFileDialog,
    QWidget,
    QProgressBar,
    QLineEdit,
    QMessageBox,
)
from PyQt6.QtCore import pyqtSignal, Qt
import structlog

logger = structlog.get_logger(__name__)

EXPORT_FORMATS = ["JSON", "CSV", "CopyQ SQLite"]
IMPORT_FORMATS = ["JSON", "CSV", "CopyQ SQLite"]

# File-dialog filters per format
_EXPORT_FILTERS: dict[str, str] = {
    "JSON": "JSON files (*.json)",
    "CSV": "CSV files (*.csv)",
    "CopyQ SQLite": "SQLite databases (*.db)",
}
_IMPORT_FILTERS: dict[str, str] = _EXPORT_FILTERS  # same extensions


class ImportExportDialog(QDialog):
    """UI for importing or exporting clipboard data.

    Signals
    -------
    import_completed(int)
        Emitted with the number of items that were imported.
    export_completed(str)
        Emitted with the absolute file path of the exported file.
    """

    import_completed = pyqtSignal(int)
    export_completed = pyqtSignal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Import / Export")
        self.setMinimumSize(500, 380)

        # Widget references
        self._export_fmt: QComboBox | None = None
        self._export_path: QLineEdit | None = None
        self._import_fmt: QComboBox | None = None
        self._import_path: QLineEdit | None = None
        self._progress: QProgressBar | None = None
        self._status_label: QLabel | None = None

        # In-memory clipboard data (set externally before export)
        self._items: list[dict[str, Any]] = []

        self._setup_ui()
        logger.info("ImportExportDialog opened")

    # ------------------------------------------------------------------
    # layout
    # ------------------------------------------------------------------

    def _setup_ui(self) -> None:
        """Build the two groups + progress bar + status label."""
        root = QVBoxLayout(self)
        root.setContentsMargins(16, 16, 16, 16)
        root.setSpacing(12)

        # ---- Export group ----------------------------------------------
        export_group = QGroupBox("Export")
        export_layout = QVBoxLayout()
        export_layout.setContentsMargins(12, 12, 12, 12)
        export_layout.setSpacing(8)

        # Format selector
        fmt_row = QHBoxLayout()
        fmt_row.addWidget(QLabel("Format:"))
        self._export_fmt = QComboBox(self)
        self._export_fmt.addItems(EXPORT_FORMATS)
        fmt_row.addWidget(self._export_fmt)
        export_layout.addLayout(fmt_row)

        # Path + Browse
        path_row = QHBoxLayout()
        self._export_path = QLineEdit(self)
        self._export_path.setReadOnly(True)
        self._export_path.setPlaceholderText("Select export path…")
        path_row.addWidget(self._export_path)

        btn_browse_export = QPushButton("Browse…")
        btn_browse_export.clicked.connect(self._browse_export_path)
        path_row.addWidget(btn_browse_export)
        export_layout.addLayout(path_row)

        # Export button
        btn_export = QPushButton("Export")
        btn_export.clicked.connect(self._on_export)
        export_layout.addWidget(btn_export)

        export_group.setLayout(export_layout)
        root.addWidget(export_group)

        # ---- Import group ----------------------------------------------
        import_group = QGroupBox("Import")
        import_layout = QVBoxLayout()
        import_layout.setContentsMargins(12, 12, 12, 12)
        import_layout.setSpacing(8)

        # Format selector
        ifmt_row = QHBoxLayout()
        ifmt_row.addWidget(QLabel("Format:"))
        self._import_fmt = QComboBox(self)
        self._import_fmt.addItems(IMPORT_FORMATS)
        ifmt_row.addWidget(self._import_fmt)
        import_layout.addLayout(ifmt_row)

        # Path + Browse
        ipath_row = QHBoxLayout()
        self._import_path = QLineEdit(self)
        self._import_path.setReadOnly(True)
        self._import_path.setPlaceholderText("Select file to import…")
        ipath_row.addWidget(self._import_path)

        btn_browse_import = QPushButton("Browse…")
        btn_browse_import.clicked.connect(self._browse_import_path)
        ipath_row.addWidget(btn_browse_import)
        import_layout.addLayout(ipath_row)

        # Import button
        btn_import = QPushButton("Import")
        btn_import.clicked.connect(self._on_import)
        import_layout.addWidget(btn_import)

        import_group.setLayout(import_layout)
        root.addWidget(import_group)

        # ---- Progress bar (hidden until an operation runs) ------------
        self._progress = QProgressBar(self)
        self._progress.setVisible(False)
        self._progress.setRange(0, 0)  # indeterminate initially
        root.addWidget(self._progress)

        # ---- Status label ----------------------------------------------
        self._status_label = QLabel("Ready.", self)
        self._status_label.setObjectName("muted")
        self._status_label.setAlignment(Qt.AlignmentFlag.AlignLeft)
        root.addWidget(self._status_label)

    # ------------------------------------------------------------------
    # public helpers
    # ------------------------------------------------------------------

    def set_items(self, items: list[dict[str, Any]]) -> None:
        """Supply the in-memory item list that will be exported.

        Parameters
        ----------
        items
            The clipboard items currently loaded in the application.
        """
        self._items = list(items)
        logger.debug("ImportExportDialog: items set for export", count=len(items))

    # ------------------------------------------------------------------
    # file-browser helpers
    # ------------------------------------------------------------------

    def _browse_export_path(self) -> None:
        """Open a save-file dialog for the export path."""
        fmt = self._export_fmt.currentText() if self._export_fmt else "JSON"
        filter_str = _EXPORT_FILTERS.get(fmt, "All files (*)")
        path, _ = QFileDialog.getSaveFileName(
            self, "Export Clipboard Data", "", filter_str
        )
        if path and self._export_path:
            self._export_path.setText(path)

    def _browse_import_path(self) -> None:
        """Open an open-file dialog for the import source."""
        fmt = self._import_fmt.currentText() if self._import_fmt else "JSON"
        filter_str = _IMPORT_FILTERS.get(fmt, "All files (*)")
        path, _ = QFileDialog.getOpenFileName(
            self, "Import Clipboard Data", "", filter_str
        )
        if path and self._import_path:
            self._import_path.setText(path)

    # ------------------------------------------------------------------
    # export
    # ------------------------------------------------------------------

    def _on_export(self) -> None:
        """Run the export based on the selected format and path."""
        fmt = self._export_fmt.currentText() if self._export_fmt else "JSON"
        path = self._export_path.text().strip() if self._export_path else ""

        if not path:
            QMessageBox.warning(self, "No Path", "Please select an export file path first.")
            return
        if not self._items:
            QMessageBox.information(self, "Nothing to Export", "No items to export.")
            return

        self._set_status("Exporting…")
        self._progress.setVisible(True)
        self._progress.setRange(0, 0)  # indeterminate

        try:
            if fmt == "JSON":
                self._export_json(path)
            elif fmt == "CSV":
                self._export_csv(path)
            elif fmt == "CopyQ SQLite":
                self._export_copyq_sqlite(path)
            else:
                raise ValueError(f"Unknown export format: {fmt}")

            self._set_status(f"Exported {len(self._items)} items to {path}")
            self.export_completed.emit(path)
            logger.info("ImportExportDialog: export complete", format=fmt, path=path)

        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "Export Error", str(exc))
            self._set_status(f"Export failed: {exc}")
            logger.error("ImportExportDialog: export failed", error=str(exc))
        finally:
            self._progress.setVisible(False)

    def _export_json(self, path: str) -> None:
        """Write items as a pretty-printed JSON array."""
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(self._items, fh, indent=2, default=str)

    def _export_csv(self, path: str) -> None:
        """Write items as CSV.  Column headers are derived from the first item."""
        if not self._items:
            return
        headers = list(self._items[0].keys())
        with open(path, "w", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(fh, fieldnames=headers, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(self._items)

    def _export_copyq_sqlite(self, path: str) -> None:
        """Write items into a minimal CopyQ-compatible SQLite database.

        Schema (simplified)::

            CREATE TABLE IF NOT EXISTS clips (
                id      INTEGER PRIMARY KEY,
                content TEXT,
                type    TEXT
            );
        """
        conn = sqlite3.connect(path)
        cur = conn.cursor()
        cur.execute(
            "CREATE TABLE IF NOT EXISTS clips ("
            "  id      INTEGER PRIMARY KEY,"
            "  content TEXT,"
            "  type    TEXT"
            ")"
        )
        for item in self._items:
            cur.execute(
                "INSERT INTO clips (content, type) VALUES (?, ?)",
                (str(item.get("content", "")), str(item.get("content_type", "text"))),
            )
        conn.commit()
        conn.close()

    # ------------------------------------------------------------------
    # import
    # ------------------------------------------------------------------

    def _on_import(self) -> None:
        """Run the import based on the selected format and path."""
        fmt = self._import_fmt.currentText() if self._import_fmt else "JSON"
        path = self._import_path.text().strip() if self._import_path else ""

        if not path:
            QMessageBox.warning(self, "No Path", "Please select a file to import first.")
            return
        if not os.path.isfile(path):
            QMessageBox.warning(self, "File Not Found", f"The file does not exist: {path}")
            return

        self._set_status("Importing…")
        self._progress.setVisible(True)
        self._progress.setRange(0, 0)

        try:
            if fmt == "JSON":
                imported = self._import_json(path)
            elif fmt == "CSV":
                imported = self._import_csv(path)
            elif fmt == "CopyQ SQLite":
                imported = self._import_copyq_sqlite(path)
            else:
                raise ValueError(f"Unknown import format: {fmt}")

            count = len(imported)
            self._set_status(f"Imported {count} item(s) from {path}")
            self.import_completed.emit(count)
            logger.info("ImportExportDialog: import complete", format=fmt, count=count)

        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "Import Error", str(exc))
            self._set_status(f"Import failed: {exc}")
            logger.error("ImportExportDialog: import failed", error=str(exc))
        finally:
            self._progress.setVisible(False)

    @staticmethod
    def _import_json(path: str) -> list[dict[str, Any]]:
        """Read and return items from a JSON file."""
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        if not isinstance(data, list):
            data = [data]
        return data

    @staticmethod
    def _import_csv(path: str) -> list[dict[str, Any]]:
        """Read and return items from a CSV file."""
        with open(path, "r", encoding="utf-8", newline="") as fh:
            reader = csv.DictReader(fh)
            return list(reader)

    @staticmethod
    def _import_copyq_sqlite(path: str) -> list[dict[str, Any]]:
        """Read items from a CopyQ-compatible SQLite database."""
        conn = sqlite3.connect(path)
        conn.row_factory = sqlite3.Row
        cur = conn.cursor()
        cur.execute("SELECT * FROM clips")
        rows = cur.fetchall()
        conn.close()
        return [
            {
                "id": row["id"],
                "content": row["content"],
                "content_type": row["type"],
            }
            for row in rows
        ]

    # ------------------------------------------------------------------
    # status label helper
    # ------------------------------------------------------------------

    def _set_status(self, message: str) -> None:
        """Update the status label text."""
        if self._status_label:
            self._status_label.setText(message)
