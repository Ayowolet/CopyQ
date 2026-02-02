"""Import and export clipboard data in various formats."""
from __future__ import annotations
import csv
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
import structlog

logger = structlog.get_logger(__name__)

# Type alias for a clipboard item as a plain dict
ClipItem = dict[str, Any]


def export_json(items: list[ClipItem], path: str) -> None:
    """Export items to a pretty-printed JSON file."""
    output = {
        "format": "copyq-ng",
        "version": "1.0",
        "exported_at": datetime.now(tz=timezone.utc).isoformat(),
        "items": items,
    }
    Path(path).write_text(json.dumps(output, indent=2, default=str), encoding="utf-8")
    logger.info("exported_json", path=path, count=len(items))


def import_json(path: str) -> list[ClipItem]:
    """Import items from a CopyQ-NG JSON export file."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    items = data.get("items", data) if isinstance(data, dict) else data
    logger.info("imported_json", path=path, count=len(items))
    return items


def export_csv(items: list[ClipItem], path: str) -> None:
    """Export items to CSV."""
    if not items:
        logger.warning("export_csv_empty")
        return
    fieldnames = list(items[0].keys())
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(items)
    logger.info("exported_csv", path=path, count=len(items))


def import_csv(path: str) -> list[ClipItem]:
    """Import items from CSV."""
    with open(path, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        items = list(reader)
    logger.info("imported_csv", path=path, count=len(items))
    return items


def export_copyq_sqlite(items: list[ClipItem], path: str) -> None:
    """Export to a CopyQ-compatible SQLite database."""
    conn = sqlite3.connect(path)
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS clips (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            content TEXT NOT NULL,
            timestamp REAL DEFAULT (julianday('now')),
            format INTEGER DEFAULT 0,
            alt TEXT,
            tags TEXT
        )
    """)
    for item in items:
        tags = ",".join(item.get("tags", []))
        cur.execute(
            "INSERT INTO clips (content, tags) VALUES (?, ?)",
            (item.get("content", ""), tags),
        )
    conn.commit()
    conn.close()
    logger.info("exported_copyq_sqlite", path=path, count=len(items))


def import_copyq_sqlite(path: str) -> list[ClipItem]:
    """Import from an existing CopyQ SQLite database.

    CopyQ stores items in a table called 'clips' with at least a 'content' TEXT column.
    Some older versions use different schemas -- we handle the common cases.
    """
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()

    # Try to discover the schema
    cur.execute("SELECT name FROM sqlite_master WHERE type='table'")
    tables = [row["name"] for row in cur.fetchall()]

    items: list[ClipItem] = []
    if "clips" in tables:
        cur.execute("PRAGMA table_info(clips)")
        columns = [row["name"] for row in cur.fetchall()]
        cur.execute("SELECT * FROM clips")
        for row in cur.fetchall():
            item: ClipItem = {col: row[col] for col in columns}
            # Normalise to our format
            if "content" not in item and "data" in item:
                item["content"] = item.pop("data")
            items.append(item)
    else:
        logger.warning("no_clips_table_found", tables=tables)

    conn.close()
    logger.info("imported_copyq_sqlite", path=path, count=len(items))
    return items
