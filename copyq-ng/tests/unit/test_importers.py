"""Unit tests for import/export helpers: JSON, CSV, and legacy CopyQ SQLite."""

import json
import os
import csv
import sqlite3

import pytest

from copyqng.utils.importers import (
    export_json,
    import_json,
    export_csv,
    import_csv,
    export_copyq_sqlite,
    import_copyq_sqlite,
)
from copyqng.models.clipboard_item import ClipboardItem


# ---------------------------------------------------------------------------
# Sample data helpers
# ---------------------------------------------------------------------------


def _sample_items() -> list[dict]:
    return [
        {
            "id": 1,
            "content": "Hello World",
            "content_type": "text",
            "source_app": "Terminal",
            "content_hash": "abc123",
            "size_bytes": 11,
            "tab_id": 1,
            "is_pinned": False,
            "is_favourite": False,
            "is_encrypted": False,
        },
        {
            "id": 2,
            "content": "https://example.com",
            "content_type": "url",
            "source_app": None,
            "content_hash": "def456",
            "size_bytes": 19,
            "tab_id": 1,
            "is_pinned": True,
            "is_favourite": False,
            "is_encrypted": False,
        },
    ]


# ---------------------------------------------------------------------------
# JSON round-trip
# ---------------------------------------------------------------------------


class TestExportImportJSON:
    def test_export_import_json_roundtrip(self, tmp_path):
        items = _sample_items()
        path = str(tmp_path / "export.json")
        export_json(items, path)
        imported = import_json(path)
        # Content should round-trip faithfully
        assert len(imported) == len(items)
        for orig, imp in zip(items, imported):
            assert orig["content"] == imp["content"]
            assert orig["content_type"] == imp["content_type"]

    def test_export_json_structure_has_metadata(self, tmp_path):
        """The exported JSON file wraps items in an envelope with metadata."""
        items = _sample_items()
        path = str(tmp_path / "meta.json")
        export_json(items, path)
        with open(path) as fh:
            data = json.load(fh)
        # Top-level must contain format / version / exported_at
        assert "format" in data or "version" in data or "exported_at" in data
        # At minimum one metadata key exists
        metadata_keys = {"format", "version", "exported_at"}
        assert len(metadata_keys & set(data.keys())) >= 1

    def test_import_json_bare_list(self, tmp_path):
        """import_json should also handle a bare JSON list (no wrapper dict)."""
        items = _sample_items()
        path = str(tmp_path / "bare.json")
        with open(path, "w") as fh:
            json.dump(items, fh)
        imported = import_json(path)
        assert len(imported) == 2
        assert imported[0]["content"] == "Hello World"


# ---------------------------------------------------------------------------
# CSV round-trip
# ---------------------------------------------------------------------------


class TestExportImportCSV:
    def test_export_import_csv_roundtrip(self, tmp_path):
        items = _sample_items()
        path = str(tmp_path / "export.csv")
        export_csv(items, path)
        imported = import_csv(path)
        assert len(imported) == len(items)
        for orig, imp in zip(items, imported):
            assert orig["content"] == imp["content"]

    def test_export_csv_empty_items_does_not_crash(self, tmp_path):
        """Exporting an empty list should not raise; file may be empty or header-only."""
        path = str(tmp_path / "empty.csv")
        # Should not raise
        export_csv([], path)
        assert os.path.exists(path)


# ---------------------------------------------------------------------------
# CopyQ SQLite round-trip
# ---------------------------------------------------------------------------


class TestExportImportCopyQSQLite:
    def test_export_import_copyq_sqlite_roundtrip(self, tmp_path):
        items = _sample_items()
        path = str(tmp_path / "export.db")
        export_copyq_sqlite(items, path)
        imported = import_copyq_sqlite(path)
        assert len(imported) == len(items)
        contents = {i["content"] for i in imported}
        assert "Hello World" in contents
        assert "https://example.com" in contents

    def test_import_copyq_sqlite_with_data_column(self, tmp_path):
        """Legacy CopyQ databases use a 'data' column instead of 'content'.
        The importer must map it correctly."""
        path = str(tmp_path / "legacy.db")
        conn = sqlite3.connect(path)
        conn.execute(
            "CREATE TABLE items ("
            "  id INTEGER PRIMARY KEY,"
            "  data TEXT,"
            "  content_type TEXT,"
            "  tab_id INTEGER"
            ")"
        )
        conn.execute("INSERT INTO items (id, data, content_type, tab_id) VALUES (1, 'legacy item', 'text', 1)")
        conn.commit()
        conn.close()

        imported = import_copyq_sqlite(path)
        assert len(imported) >= 1
        assert imported[0]["content"] == "legacy item"
