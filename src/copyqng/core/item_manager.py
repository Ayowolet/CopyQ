"""Item management for clipboard entries.

This module provides high-level item management:
- Add items with automatic deduplication
- Retrieve and search items
- Pin/favorite functionality
- Tag and note management
- LRU tracking
- Max items enforcement
"""

from datetime import datetime, timezone
from typing import Dict, List, Optional, Set

from copyqng.config.settings import get_settings
from copyqng.core.tab_manager import get_tab_manager
from copyqng.storage.models import ClipboardItem
from copyqng.storage.repositories import ItemRepository, NoteRepository, TagRepository
from copyqng.utils.content_detection import detect_content_types, is_sensitive_content
from copyqng.utils.logger import get_logger

logger = get_logger(__name__)


class ItemManager:
    """Manages clipboard items."""

    def __init__(self) -> None:
        """Initialize item manager."""
        self.settings = get_settings()
        self.tab_manager = get_tab_manager()

    def add_item(
        self,
        data: Dict[str, bytes],
        tab_name: Optional[str] = None,
        source_app: Optional[str] = None,
        source_window_title: Optional[str] = None,
        auto_tag: bool = True,
    ) -> Optional[ClipboardItem]:
        """Add a new clipboard item.

        Args:
            data: Dictionary of MIME type to content
            tab_name: Tab to add to (None = active tab)
            source_app: Source application name
            source_window_title: Source window title
            auto_tag: Automatically tag based on content detection

        Returns:
            Created ClipboardItem or None if duplicate or blocked
        """
        # Get tab
        if tab_name:
            tab = self.tab_manager.get_tab_by_name(tab_name)
            if not tab:
                logger.warning("tab_not_found", tab_name=tab_name)
                return None
        else:
            tab = self.tab_manager.get_active_tab()
            if not tab:
                logger.error("no_active_tab")
                return None

        # Check if app is blocked
        if source_app and self._is_app_blocked(source_app):
            logger.info("item_from_blocked_app_skipped", app=source_app)
            return None

        # Check for duplicates
        with ItemRepository() as item_repo:
            content_hash = item_repo._calculate_content_hash(data)

            # Check for recent duplicates in this tab
            recent_items = item_repo.list_by_tab(tab.id, limit=10)
            for recent in recent_items:
                if recent.content_hash == content_hash:
                    logger.debug("duplicate_item_skipped", hash=content_hash[:8])
                    # Update accessed_at for LRU
                    recent.accessed_at = datetime.now(timezone.utc)
                    return None

            # Create item
            item = item_repo.create(
                tab_id=tab.id,
                data=data,
                source_app=source_app,
                source_window_title=source_window_title,
            )

            logger.info(
                "item_added",
                item_id=item.id,
                tab_name=tab.name,
                mime_types=list(data.keys()),
            )

            # Auto-tag if enabled
            if auto_tag:
                self._auto_tag_item(item, data)

            # Enforce max items limit
            self._enforce_max_items(tab)

            return item

    def _is_app_blocked(self, app_name: str) -> bool:
        """Check if application is blocked.

        Args:
            app_name: Application name

        Returns:
            True if blocked, False otherwise
        """
        blocked_apps = self.settings.blocked_apps
        return app_name.lower() in [app.lower() for app in blocked_apps]

    def _auto_tag_item(self, item: ClipboardItem, data: Dict[str, bytes]) -> None:
        """Automatically tag item based on content detection.

        Args:
            item: Clipboard item
            data: Item data dictionary
        """
        # Get text content for detection
        text_content = data.get("text/plain", b"").decode("utf-8", errors="ignore")
        if not text_content:
            return

        # Detect content types
        content_types = detect_content_types(text_content)

        # Check for sensitive content
        if is_sensitive_content(text_content):
            content_types.add("sensitive")

        # Add tags
        with TagRepository() as tag_repo:
            for content_type in content_types:
                tag_name = content_type.value if hasattr(content_type, "value") else str(content_type)
                try:
                    tag_repo.add_tag(item.id, tag_name)
                    logger.debug("auto_tag_added", item_id=item.id, tag=tag_name)
                except Exception as e:
                    logger.debug("auto_tag_failed", item_id=item.id, tag=tag_name, error=str(e))

    def _enforce_max_items(self, tab: any) -> None:
        """Enforce max items limit for a tab.

        Removes oldest non-pinned items if limit exceeded.

        Args:
            tab: Tab instance
        """
        max_items = tab.max_items if tab.max_items else self.settings.max_items

        with ItemRepository() as item_repo:
            items = item_repo.list_by_tab(tab.id)

            if len(items) <= max_items:
                return

            # Sort by creation date (oldest first), pinned items last
            items_sorted = sorted(items, key=lambda x: (x.is_pinned, x.created_at))

            # Calculate how many to remove
            to_remove = len(items) - max_items

            # Remove oldest non-pinned items
            removed_count = 0
            for item in items_sorted:
                if removed_count >= to_remove:
                    break

                if not item.is_pinned:
                    item_repo.delete(item.id)
                    removed_count += 1

            if removed_count > 0:
                logger.info("max_items_enforced", tab_name=tab.name, removed=removed_count)

    def get_item(self, item_id: int) -> Optional[ClipboardItem]:
        """Get item by ID and update accessed_at.

        Args:
            item_id: Item ID

        Returns:
            ClipboardItem instance or None if not found
        """
        with ItemRepository() as repo:
            item = repo.get_by_id(item_id, load_data=True)
            if item:
                # Update LRU timestamp
                item.accessed_at = datetime.now(timezone.utc)
                logger.debug("item_accessed", item_id=item_id)
            return item

    def get_item_data(self, item_id: int, mime_type: Optional[str] = None) -> Dict[str, bytes]:
        """Get item data content.

        Args:
            item_id: Item ID
            mime_type: Specific MIME type (None = all)

        Returns:
            Dictionary of MIME type to content
        """
        with ItemRepository() as repo:
            return repo.get_item_data(item_id, mime_type)

    def search_items(
        self,
        query: Optional[str] = None,
        tab_name: Optional[str] = None,
        tags: Optional[List[str]] = None,
        mime_type: Optional[str] = None,
        is_pinned: Optional[bool] = None,
        is_favorite: Optional[bool] = None,
        limit: int = 100,
    ) -> List[ClipboardItem]:
        """Search for items.

        Args:
            query: Search query
            tab_name: Filter by tab name
            tags: Filter by tags (must have all)
            mime_type: Filter by MIME type
            is_pinned: Filter by pinned status
            is_favorite: Filter by favorite status
            limit: Maximum results

        Returns:
            List of matching items
        """
        tab_id = None
        if tab_name:
            tab = self.tab_manager.get_tab_by_name(tab_name)
            if tab:
                tab_id = tab.id

        with ItemRepository() as repo:
            # Basic search
            items = repo.search(query=query, tab_id=tab_id, mime_type=mime_type, limit=limit * 2)

            # Apply additional filters
            filtered = []
            for item in items:
                # Pin filter
                if is_pinned is not None and item.is_pinned != is_pinned:
                    continue

                # Favorite filter
                if is_favorite is not None and item.is_favorite != is_favorite:
                    continue

                # Tag filter
                if tags:
                    with TagRepository() as tag_repo:
                        item_tags = set(tag_repo.get_item_tags(item.id))
                        if not all(tag in item_tags for tag in tags):
                            continue

                filtered.append(item)

                if len(filtered) >= limit:
                    break

            return filtered

    def delete_item(self, item_id: int) -> bool:
        """Delete an item.

        Args:
            item_id: Item ID

        Returns:
            True if deleted, False if not found or pinned
        """
        item = self.get_item(item_id)
        if not item:
            return False

        if item.is_pinned:
            logger.warning("cannot_delete_pinned_item", item_id=item_id)
            return False

        with ItemRepository() as repo:
            deleted = repo.delete(item_id)
            if deleted:
                logger.info("item_deleted", item_id=item_id)
            return deleted

    def pin_item(self, item_id: int, pinned: bool = True) -> bool:
        """Pin or unpin an item.

        Args:
            item_id: Item ID
            pinned: True to pin, False to unpin

        Returns:
            True if updated, False if not found
        """
        item = self.get_item(item_id)
        if not item:
            return False

        item.is_pinned = pinned
        logger.info("item_pin_updated", item_id=item_id, pinned=pinned)
        return True

    def favorite_item(self, item_id: int, favorite: bool = True) -> bool:
        """Mark item as favorite.

        Args:
            item_id: Item ID
            favorite: True to favorite, False to unfavorite

        Returns:
            True if updated, False if not found
        """
        item = self.get_item(item_id)
        if not item:
            return False

        item.is_favorite = favorite
        logger.info("item_favorite_updated", item_id=item_id, favorite=favorite)
        return True

    def add_tag(self, item_id: int, tag: str) -> bool:
        """Add a tag to an item.

        Args:
            item_id: Item ID
            tag: Tag name

        Returns:
            True if added, False if item not found or tag exists
        """
        item = self.get_item(item_id)
        if not item:
            return False

        try:
            with TagRepository() as repo:
                repo.add_tag(item_id, tag)
            logger.info("tag_added_to_item", item_id=item_id, tag=tag)
            return True
        except Exception as e:
            logger.error("tag_add_failed", item_id=item_id, tag=tag, error=str(e))
            return False

    def remove_tag(self, item_id: int, tag: str) -> bool:
        """Remove a tag from an item.

        Args:
            item_id: Item ID
            tag: Tag name

        Returns:
            True if removed, False if not found
        """
        with TagRepository() as repo:
            removed = repo.remove_tag(item_id, tag)
            if removed:
                logger.info("tag_removed_from_item", item_id=item_id, tag=tag)
            return removed

    def get_item_tags(self, item_id: int) -> List[str]:
        """Get all tags for an item.

        Args:
            item_id: Item ID

        Returns:
            List of tag names
        """
        with TagRepository() as repo:
            return repo.get_item_tags(item_id)

    def add_note(self, item_id: int, note: str) -> bool:
        """Add a note to an item.

        Args:
            item_id: Item ID
            note: Note text

        Returns:
            True if added, False if item not found
        """
        item = self.get_item(item_id)
        if not item:
            return False

        with NoteRepository() as repo:
            repo.add_note(item_id, note)
        logger.info("note_added_to_item", item_id=item_id)
        return True

    def get_item_notes(self, item_id: int) -> List[any]:
        """Get all notes for an item.

        Args:
            item_id: Item ID

        Returns:
            List of ItemNote instances
        """
        with NoteRepository() as repo:
            return repo.get_item_notes(item_id)

    def list_items_by_tab(
        self,
        tab_name: Optional[str] = None,
        limit: Optional[int] = None,
        offset: int = 0,
    ) -> List[ClipboardItem]:
        """List items in a tab.

        Args:
            tab_name: Tab name (None = active tab)
            limit: Maximum items to return
            offset: Number of items to skip

        Returns:
            List of items ordered by creation date (newest first)
        """
        # Get tab
        if tab_name:
            tab = self.tab_manager.get_tab_by_name(tab_name)
        else:
            tab = self.tab_manager.get_active_tab()

        if not tab:
            return []

        with ItemRepository() as repo:
            return repo.list_by_tab(tab.id, limit=limit, offset=offset)


# Global item manager instance
_item_manager: Optional[ItemManager] = None


def get_item_manager() -> ItemManager:
    """Get global item manager instance (singleton pattern).

    Returns:
        ItemManager instance
    """
    global _item_manager
    if _item_manager is None:
        _item_manager = ItemManager()
    return _item_manager


def reset_item_manager() -> None:
    """Reset the global item manager instance.

    Useful for testing or reinitialization.
    """
    global _item_manager
    _item_manager = None
