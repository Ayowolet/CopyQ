"""Tab management for organizing clipboard items.

This module provides high-level tab management:
- Create, delete, rename tabs
- List and activate tabs
- Per-tab configuration
- Default tab initialization
"""

from typing import List, Optional

from copyqng.config.settings import get_settings
from copyqng.storage.database import get_session
from copyqng.storage.models import Tab
from copyqng.storage.repositories import TabRepository
from copyqng.utils.logger import get_logger

logger = get_logger(__name__)


class TabManager:
    """Manages clipboard tabs."""

    def __init__(self) -> None:
        """Initialize tab manager."""
        self.settings = get_settings()
        self._active_tab_id: Optional[int] = None
        self._ensure_default_tabs()

    def _ensure_default_tabs(self) -> None:
        """Ensure default tabs exist on first run."""
        with TabRepository() as repo:
            existing = repo.list_all()

            if not existing:
                # Create default clipboard tab
                default_tab = repo.create(
                    name=self.settings.clipboard_tab_name,
                    icon="clipboard",
                )
                self._active_tab_id = default_tab.id
                logger.info("default_tab_created", tab_name=default_tab.name)

                # Create favorites tab
                favorites_tab = repo.create(
                    name="favorites",
                    icon="star",
                )
                logger.info("favorites_tab_created")
            else:
                # Set active tab to first tab
                self._active_tab_id = existing[0].id

    def create_tab(
        self,
        name: str,
        icon: Optional[str] = None,
        max_items: Optional[int] = None,
        store_items: bool = True,
    ) -> Tab:
        """Create a new tab.

        Args:
            name: Tab name (must be unique)
            icon: Optional icon name
            max_items: Max items for this tab (None = use global default)
            store_items: Whether to persist items in this tab

        Returns:
            Created Tab instance

        Raises:
            ValueError: If tab with name already exists
        """
        with TabRepository() as repo:
            # Check if tab exists
            existing = repo.get_by_name(name)
            if existing:
                raise ValueError(f"Tab '{name}' already exists")

            tab = repo.create(
                name=name,
                icon=icon,
                max_items=max_items,
                store_items=store_items,
            )

            logger.info("tab_created", tab_id=tab.id, name=name)
            return tab

    def delete_tab(self, name: str) -> bool:
        """Delete a tab and all its items.

        Args:
            name: Tab name

        Returns:
            True if deleted, False if not found

        Raises:
            ValueError: If trying to delete the last tab
        """
        with TabRepository() as repo:
            # Check if it's the last tab
            all_tabs = repo.list_all()
            if len(all_tabs) <= 1:
                raise ValueError("Cannot delete the last tab")

            tab = repo.get_by_name(name)
            if not tab:
                return False

            # If deleting active tab, switch to another
            if tab.id == self._active_tab_id:
                other_tab = next((t for t in all_tabs if t.id != tab.id), None)
                if other_tab:
                    self._active_tab_id = other_tab.id

            deleted = repo.delete(tab.id)
            if deleted:
                logger.info("tab_deleted", tab_name=name)

            return deleted

    def rename_tab(self, old_name: str, new_name: str) -> bool:
        """Rename a tab.

        Args:
            old_name: Current tab name
            new_name: New tab name

        Returns:
            True if renamed, False if old tab not found

        Raises:
            ValueError: If new name already exists
        """
        with TabRepository() as repo:
            # Check if new name exists
            existing = repo.get_by_name(new_name)
            if existing:
                raise ValueError(f"Tab '{new_name}' already exists")

            tab = repo.get_by_name(old_name)
            if not tab:
                return False

            repo.update(tab.id, name=new_name)
            logger.info("tab_renamed", old_name=old_name, new_name=new_name)
            return True

    def list_tabs(self) -> List[Tab]:
        """Get all tabs.

        Returns:
            List of Tab instances ordered by creation date
        """
        with TabRepository() as repo:
            return repo.list_all()

    def get_tab_by_name(self, name: str) -> Optional[Tab]:
        """Get tab by name.

        Args:
            name: Tab name

        Returns:
            Tab instance or None if not found
        """
        with TabRepository() as repo:
            return repo.get_by_name(name)

    def get_tab_by_id(self, tab_id: int) -> Optional[Tab]:
        """Get tab by ID.

        Args:
            tab_id: Tab ID

        Returns:
            Tab instance or None if not found
        """
        with TabRepository() as repo:
            return repo.get_by_id(tab_id)

    def set_active_tab(self, name: str) -> bool:
        """Set the active tab.

        Args:
            name: Tab name

        Returns:
            True if set, False if tab not found
        """
        tab = self.get_tab_by_name(name)
        if tab:
            self._active_tab_id = tab.id
            logger.info("active_tab_changed", tab_name=name)
            return True
        return False

    def get_active_tab(self) -> Optional[Tab]:
        """Get the currently active tab.

        Returns:
            Active Tab instance or None
        """
        if self._active_tab_id:
            return self.get_tab_by_id(self._active_tab_id)
        return None

    def get_active_tab_name(self) -> Optional[str]:
        """Get the active tab name.

        Returns:
            Tab name or None
        """
        tab = self.get_active_tab()
        return tab.name if tab else None

    def update_tab_settings(
        self,
        name: str,
        icon: Optional[str] = None,
        max_items: Optional[int] = None,
        store_items: Optional[bool] = None,
    ) -> bool:
        """Update tab settings.

        Args:
            name: Tab name
            icon: New icon name
            max_items: New max items limit
            store_items: Whether to persist items

        Returns:
            True if updated, False if tab not found
        """
        with TabRepository() as repo:
            tab = repo.get_by_name(name)
            if not tab:
                return False

            updates = {}
            if icon is not None:
                updates["icon"] = icon
            if max_items is not None:
                updates["max_items"] = max_items
            if store_items is not None:
                updates["store_items"] = store_items

            if updates:
                repo.update(tab.id, **updates)
                logger.info("tab_settings_updated", tab_name=name, updates=list(updates.keys()))

            return True

    def get_tab_item_count(self, name: str) -> int:
        """Get the number of items in a tab.

        Args:
            name: Tab name

        Returns:
            Item count or 0 if tab not found
        """
        tab = self.get_tab_by_name(name)
        if tab:
            return len(tab.items)
        return 0

    def tab_exists(self, name: str) -> bool:
        """Check if a tab exists.

        Args:
            name: Tab name

        Returns:
            True if tab exists, False otherwise
        """
        return self.get_tab_by_name(name) is not None


# Global tab manager instance
_tab_manager: Optional[TabManager] = None


def get_tab_manager() -> TabManager:
    """Get global tab manager instance (singleton pattern).

    Returns:
        TabManager instance
    """
    global _tab_manager
    if _tab_manager is None:
        _tab_manager = TabManager()
    return _tab_manager


def reset_tab_manager() -> None:
    """Reset the global tab manager instance.

    Useful for testing or reinitialization.
    """
    global _tab_manager
    _tab_manager = None
