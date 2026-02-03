"""CopyQ JSON format importer.

This module provides functionality to import clipboard data from CopyQ's JSON export format.

To export from CopyQ:
    copyq eval 'JSON.stringify(exportData())' > copyq_export.json

Or use CopyQ's File > Export menu with JSON format.
"""

import base64
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any, Optional

from copyqng.storage.repositories import ItemRepository, TabRepository
from copyqng.utils.logger import get_logger

logger = get_logger(__name__)


class CopyQJSONImporter:
    """Importer for CopyQ JSON export format."""

    def __init__(
        self,
        tab_repo: Optional[TabRepository] = None,
        item_repo: Optional[ItemRepository] = None,
    ) -> None:
        """Initialize importer.

        Args:
            tab_repo: Tab repository instance (creates new if None)
            item_repo: Item repository instance (creates new if None)
        """
        self.tab_repo = tab_repo or TabRepository()
        self.item_repo = item_repo or ItemRepository()

    def import_from_file(
        self,
        file_path: Path,
        progress_callback: Optional[Callable[[int, int, str], None]] = None,
    ) -> dict[str, int]:
        """Import clipboard data from JSON file.

        Args:
            file_path: Path to JSON export file
            progress_callback: Optional callback(current, total, message)

        Returns:
            Dictionary with import statistics (tabs_created, items_created, errors)

        Raises:
            FileNotFoundError: If file doesn't exist
            json.JSONDecodeError: If file is not valid JSON
        """
        if not file_path.exists():
            raise FileNotFoundError(f"Import file not found: {file_path}")

        logger.info("import_started", file_path=str(file_path))

        with open(file_path, encoding="utf-8") as f:
            data = json.load(f)

        return self.import_from_dict(data, progress_callback)

    def import_from_dict(
        self,
        data: dict[str, Any],
        progress_callback: Optional[Callable[[int, int, str], None]] = None,
    ) -> dict[str, int]:
        """Import clipboard data from dictionary.

        Args:
            data: Parsed JSON data from CopyQ export
            progress_callback: Optional callback(current, total, message)

        Returns:
            Dictionary with import statistics
        """
        stats = {"tabs_created": 0, "items_created": 0, "items_skipped": 0, "errors": 0}

        # CopyQ JSON export structure varies, handle different formats
        if "tabs" in data:
            tabs_data = data["tabs"]
        elif isinstance(data, list):
            # Direct list of tabs
            tabs_data = data
        else:
            # Try to find tabs in the structure
            tabs_data = self._find_tabs_in_data(data)

        total_tabs = len(tabs_data) if tabs_data else 0
        logger.info("import_processing", total_tabs=total_tabs)

        if not tabs_data:
            logger.warning("no_tabs_found_in_export")
            return stats

        for tab_idx, tab_data in enumerate(tabs_data):
            try:
                self._import_tab(tab_data, stats, progress_callback, tab_idx, total_tabs)
            except Exception as e:
                stats["errors"] += 1
                logger.error("tab_import_failed", tab_index=tab_idx, error=str(e))

        logger.info("import_completed", **stats)
        return stats

    def _find_tabs_in_data(self, data: dict[str, Any]) -> list[dict[str, Any]]:
        """Try to find tabs in various CopyQ export formats.

        Args:
            data: Export data

        Returns:
            List of tab data dictionaries
        """
        # Try common keys
        for key in ["tabs", "data", "clipboard", "items"]:
            if key in data and isinstance(data[key], list):
                return data[key]

        return []

    def _import_tab(
        self,
        tab_data: dict[str, Any],
        stats: dict[str, int],
        progress_callback: Optional[Callable[[int, int, str], None]],
        tab_idx: int,
        total_tabs: int,
    ) -> None:
        """Import a single tab.

        Args:
            tab_data: Tab data dictionary
            stats: Statistics dictionary to update
            progress_callback: Progress callback
            tab_idx: Current tab index
            total_tabs: Total number of tabs
        """
        # Get tab name (various formats)
        tab_name = tab_data.get("name") or tab_data.get("tabName") or f"imported_tab_{tab_idx}"

        # Check if tab already exists
        existing_tab = self.tab_repo.get_by_name(tab_name)
        if existing_tab:
            logger.info("tab_exists_using_existing", name=tab_name)
            tab = existing_tab
        else:
            # Create new tab
            tab = self.tab_repo.create(name=tab_name)
            stats["tabs_created"] += 1
            logger.info("tab_created", name=tab_name, tab_id=tab.id)

        if progress_callback:
            progress_callback(tab_idx, total_tabs, f"Processing tab: {tab_name}")

        # Get items from tab
        items_data = tab_data.get("items", [])
        if not items_data:
            # Try alternative formats
            items_data = tab_data.get("clipboardItems", []) or tab_data.get("data", [])

        total_items = len(items_data)
        logger.info("tab_items_found", tab_name=tab_name, item_count=total_items)

        for item_idx, item_data in enumerate(items_data):
            try:
                self._import_item(tab.id, item_data, stats)

                if progress_callback and item_idx % 10 == 0:
                    progress_callback(
                        item_idx,
                        total_items,
                        f"Importing items from {tab_name}: {item_idx}/{total_items}",
                    )
            except Exception as e:
                stats["errors"] += 1
                logger.error(
                    "item_import_failed",
                    tab_name=tab_name,
                    item_index=item_idx,
                    error=str(e),
                )

    def _import_item(
        self,
        tab_id: int,
        item_data: dict[str, Any],
        stats: dict[str, int],
    ) -> None:
        """Import a single clipboard item.

        Args:
            tab_id: Tab ID to import into
            item_data: Item data dictionary
            stats: Statistics dictionary to update
        """
        # Extract MIME type data
        mime_data = {}

        # CopyQ stores data as MIME type → base64-encoded content
        if "data" in item_data and isinstance(item_data["data"], dict):
            for mime_type, content in item_data["data"].items():
                if isinstance(content, str):
                    try:
                        # Try to decode base64
                        decoded = base64.b64decode(content)
                        mime_data[mime_type] = decoded
                    except Exception:
                        # If not base64, store as-is
                        mime_data[mime_type] = content.encode("utf-8")
                elif isinstance(content, bytes):
                    mime_data[mime_type] = content

        # Fallback: check for direct content fields
        if not mime_data:
            if "text" in item_data:
                mime_data["text/plain"] = item_data["text"].encode("utf-8")
            if "html" in item_data:
                mime_data["text/html"] = item_data["html"].encode("utf-8")

        if not mime_data:
            stats["items_skipped"] += 1
            logger.warning("item_has_no_data_skipping")
            return

        # Create item
        source_app = item_data.get("sourceApp") or item_data.get("application")
        source_window = item_data.get("sourceWindow") or item_data.get("windowTitle")

        item = self.item_repo.create(
            tab_id=tab_id,
            data=mime_data,
            source_app=source_app,
            source_window_title=source_window,
        )

        stats["items_created"] += 1
        logger.debug("item_imported", item_id=item.id, tab_id=tab_id)

    def import_from_json_string(
        self,
        json_string: str,
        progress_callback: Optional[Callable[[int, int, str], None]] = None,
    ) -> dict[str, int]:
        """Import clipboard data from JSON string.

        Args:
            json_string: JSON string from CopyQ export
            progress_callback: Optional callback(current, total, message)

        Returns:
            Dictionary with import statistics

        Raises:
            json.JSONDecodeError: If string is not valid JSON
        """
        data = json.loads(json_string)
        return self.import_from_dict(data, progress_callback)


def import_copyq_json(
    file_path: Path,
    progress_callback: Optional[Callable[[int, int, str], None]] = None,
) -> dict[str, int]:
    """Convenience function to import CopyQ JSON export.

    Args:
        file_path: Path to JSON export file
        progress_callback: Optional progress callback

    Returns:
        Import statistics dictionary

    Example:
        >>> stats = import_copyq_json(Path("copyq_export.json"))
        >>> print(f"Created {stats['tabs_created']} tabs, {stats['items_created']} items")
    """
    importer = CopyQJSONImporter()
    return importer.import_from_file(file_path, progress_callback)
