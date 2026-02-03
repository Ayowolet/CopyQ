"""Repository pattern for database access.

This module provides data access layer using the repository pattern:
- TabRepository: CRUD operations for tabs
- ItemRepository: CRUD operations for clipboard items
- TagRepository: Tag management
- NoteRepository: Note management

Each repository provides a clean interface to the database models.
"""

import hashlib
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

from sqlalchemy import and_, desc, select
from sqlalchemy.orm import Session, joinedload

from copyqng.config.settings import get_settings
from copyqng.storage.database import get_session
from copyqng.storage.models import ClipboardItem, ItemData, ItemNote, ItemTag, Tab
from copyqng.utils.logger import get_logger

logger = get_logger(__name__)


class TabRepository:
    """Repository for Tab operations."""

    def __init__(self, session: Optional[Session] = None) -> None:
        """Initialize repository.

        Args:
            session: Database session (creates new if None)
        """
        self.session = session
        self._owns_session = session is None

    def __enter__(self) -> "TabRepository":
        """Context manager entry."""
        if self._owns_session:
            self.session = get_session().__enter__()
        return self

    def __exit__(self, *args: Any) -> None:
        """Context manager exit."""
        if self._owns_session and self.session:
            self.session.__exit__(*args)

    def create(self, name: str, icon: Optional[str] = None, **kwargs: Any) -> Tab:
        """Create a new tab.

        Args:
            name: Tab name (must be unique)
            icon: Optional icon name
            **kwargs: Additional tab attributes

        Returns:
            Created Tab instance
        """
        tab = Tab(name=name, icon=icon, **kwargs)
        if self.session:
            self.session.add(tab)
            self.session.commit()
            self.session.refresh(tab)
        logger.info("tab_created", tab_id=tab.id, name=name)
        return tab

    def get_by_id(self, tab_id: int) -> Optional[Tab]:
        """Get tab by ID.

        Args:
            tab_id: Tab ID

        Returns:
            Tab instance or None if not found
        """
        if not self.session:
            return None
        return self.session.get(Tab, tab_id)

    def get_by_name(self, name: str) -> Optional[Tab]:
        """Get tab by name.

        Args:
            name: Tab name

        Returns:
            Tab instance or None if not found
        """
        if not self.session:
            return None
        stmt = select(Tab).where(Tab.name == name)
        return self.session.execute(stmt).scalar_one_or_none()

    def list_all(self) -> list[Tab]:
        """Get all tabs ordered by creation date.

        Returns:
            List of all tabs
        """
        if not self.session:
            return []
        stmt = select(Tab).order_by(Tab.created_at)
        return list(self.session.execute(stmt).scalars().all())

    def update(self, tab_id: int, **kwargs: Any) -> Optional[Tab]:
        """Update tab attributes.

        Args:
            tab_id: Tab ID
            **kwargs: Attributes to update

        Returns:
            Updated Tab instance or None if not found
        """
        tab = self.get_by_id(tab_id)
        if tab and self.session:
            for key, value in kwargs.items():
                setattr(tab, key, value)
            tab.updated_at = datetime.utcnow()
            self.session.commit()
            self.session.refresh(tab)
            logger.info("tab_updated", tab_id=tab_id)
        return tab

    def delete(self, tab_id: int) -> bool:
        """Delete a tab and all its items.

        Args:
            tab_id: Tab ID

        Returns:
            True if deleted, False if not found
        """
        tab = self.get_by_id(tab_id)
        if tab and self.session:
            self.session.delete(tab)
            self.session.commit()
            logger.info("tab_deleted", tab_id=tab_id, name=tab.name)
            return True
        return False


class ItemRepository:
    """Repository for ClipboardItem operations."""

    def __init__(self, session: Optional[Session] = None) -> None:
        """Initialize repository.

        Args:
            session: Database session (creates new if None)
        """
        self.session = session
        self._owns_session = session is None
        self.settings = get_settings()

    def __enter__(self) -> "ItemRepository":
        """Context manager entry."""
        if self._owns_session:
            self.session = get_session().__enter__()
        return self

    def __exit__(self, *args: Any) -> None:
        """Context manager exit."""
        if self._owns_session and self.session:
            self.session.__exit__(*args)

    def _calculate_content_hash(self, data: dict[str, bytes]) -> str:
        """Calculate content hash from item data.

        Args:
            data: Dictionary of MIME type to content

        Returns:
            SHA256 hash of text/plain content (or first available content)
        """
        # Prefer text/plain for hashing
        content = data.get("text/plain", b"")
        if not content:
            # Fall back to first available content
            content = next(iter(data.values()), b"")

        if isinstance(content, str):
            content = content.encode("utf-8")

        return hashlib.sha256(content).hexdigest()

    def _store_data(self, item: ClipboardItem, data: dict[str, bytes]) -> None:
        """Store item data (inline or external).

        Args:
            item: ClipboardItem instance
            data: Dictionary of MIME type to content
        """
        if not self.session:
            return

        for mime_type, content in data.items():
            if isinstance(content, str):
                content = content.encode("utf-8")

            size_bytes = len(content)
            is_external = size_bytes > self.settings.item_data_threshold

            if is_external:
                # Store externally
                external_path = self._get_external_path(item.id, mime_type)
                external_path.parent.mkdir(parents=True, exist_ok=True)
                external_path.write_bytes(content)

                item_data = ItemData(
                    item_id=item.id,
                    mime_type=mime_type,
                    data=None,
                    external_path=str(external_path),
                    is_external=True,
                    size_bytes=size_bytes,
                )
            else:
                # Store inline
                item_data = ItemData(
                    item_id=item.id,
                    mime_type=mime_type,
                    data=content,
                    external_path=None,
                    is_external=False,
                    size_bytes=size_bytes,
                )

            self.session.add(item_data)

    def _get_external_path(self, item_id: int, mime_type: str) -> Path:
        """Get external storage path for item data.

        Args:
            item_id: Item ID
            mime_type: MIME type

        Returns:
            Path to external data file
        """
        # Create hash-based path structure
        hash_input = f"{item_id}:{mime_type}"
        file_hash = hashlib.sha256(hash_input.encode()).hexdigest()

        base_path = self.settings.get_external_data_path()
        # Split hash into subdirectories for better file system performance
        return base_path / file_hash[:2] / file_hash[2:4] / f"{file_hash}.dat"

    def create(
        self,
        tab_id: int,
        data: dict[str, bytes],
        source_app: Optional[str] = None,
        source_window_title: Optional[str] = None,
        **kwargs: Any,
    ) -> ClipboardItem:
        """Create a new clipboard item.

        Args:
            tab_id: Tab ID
            data: Dictionary of MIME type to content
            source_app: Source application name
            source_window_title: Source window title
            **kwargs: Additional item attributes

        Returns:
            Created ClipboardItem instance
        """
        content_hash = self._calculate_content_hash(data)

        item = ClipboardItem(
            tab_id=tab_id,
            content_hash=content_hash,
            source_app=source_app,
            source_window_title=source_window_title,
            **kwargs,
        )

        if self.session:
            self.session.add(item)
            self.session.flush()  # Get item.id before storing data
            self._store_data(item, data)
            self.session.commit()
            self.session.refresh(item)

        logger.info("item_created", item_id=item.id, tab_id=tab_id, hash=content_hash[:8])
        return item

    def get_by_id(self, item_id: int, load_data: bool = False) -> Optional[ClipboardItem]:
        """Get item by ID.

        Args:
            item_id: Item ID
            load_data: Whether to eagerly load item data

        Returns:
            ClipboardItem instance or None if not found
        """
        if not self.session:
            return None

        if load_data:
            stmt = (
                select(ClipboardItem)
                .where(ClipboardItem.id == item_id)
                .options(joinedload(ClipboardItem.data))
            )
            return self.session.execute(stmt).unique().scalar_one_or_none()
        else:
            return self.session.get(ClipboardItem, item_id)

    def get_item_data(self, item_id: int, mime_type: Optional[str] = None) -> dict[str, bytes]:
        """Get item data content.

        Args:
            item_id: Item ID
            mime_type: Specific MIME type to retrieve (or all if None)

        Returns:
            Dictionary of MIME type to content
        """
        if not self.session:
            return {}

        stmt = select(ItemData).where(ItemData.item_id == item_id)
        if mime_type:
            stmt = stmt.where(ItemData.mime_type == mime_type)

        data_items = self.session.execute(stmt).scalars().all()

        result = {}
        for data_item in data_items:
            if data_item.is_external and data_item.external_path:
                # Load from external file
                external_path = Path(data_item.external_path)
                if external_path.exists():
                    result[data_item.mime_type] = external_path.read_bytes()
            elif data_item.data:
                # Load inline data
                result[data_item.mime_type] = data_item.data

        return result

    def list_by_tab(
        self,
        tab_id: int,
        limit: Optional[int] = None,
        offset: int = 0,
    ) -> list[ClipboardItem]:
        """Get items in a tab.

        Args:
            tab_id: Tab ID
            limit: Maximum number of items to return
            offset: Number of items to skip

        Returns:
            List of clipboard items ordered by creation date (newest first)
        """
        if not self.session:
            return []

        stmt = (
            select(ClipboardItem)
            .where(ClipboardItem.tab_id == tab_id)
            .order_by(desc(ClipboardItem.created_at))
        )

        if offset:
            stmt = stmt.offset(offset)
        if limit:
            stmt = stmt.limit(limit)

        return list(self.session.execute(stmt).scalars().all())

    def search(
        self,
        query: Optional[str] = None,
        tab_id: Optional[int] = None,
        mime_type: Optional[str] = None,
        limit: int = 100,
    ) -> list[ClipboardItem]:
        """Search for items.

        Args:
            query: Search query (searches content hash for now)
            tab_id: Filter by tab ID
            mime_type: Filter by MIME type
            limit: Maximum results

        Returns:
            List of matching items
        """
        if not self.session:
            return []

        stmt = select(ClipboardItem).order_by(desc(ClipboardItem.created_at))

        if tab_id:
            stmt = stmt.where(ClipboardItem.tab_id == tab_id)

        if query:
            stmt = stmt.where(ClipboardItem.content_hash.like(f"%{query}%"))

        if mime_type:
            stmt = stmt.join(ItemData).where(ItemData.mime_type == mime_type)

        stmt = stmt.limit(limit)

        return list(self.session.execute(stmt).scalars().all())

    def delete(self, item_id: int) -> bool:
        """Delete an item and its data.

        Args:
            item_id: Item ID

        Returns:
            True if deleted, False if not found
        """
        item = self.get_by_id(item_id, load_data=True)
        if item and self.session:
            # Delete external files
            for data_item in item.data:
                if data_item.is_external and data_item.external_path:
                    external_path = Path(data_item.external_path)
                    if external_path.exists():
                        external_path.unlink()

            self.session.delete(item)
            self.session.commit()
            logger.info("item_deleted", item_id=item_id)
            return True
        return False


class TagRepository:
    """Repository for ItemTag operations."""

    def __init__(self, session: Optional[Session] = None) -> None:
        """Initialize repository."""
        self.session = session
        self._owns_session = session is None

    def __enter__(self) -> "TagRepository":
        """Context manager entry."""
        if self._owns_session:
            self.session = get_session().__enter__()
        return self

    def __exit__(self, *args: Any) -> None:
        """Context manager exit."""
        if self._owns_session and self.session:
            self.session.__exit__(*args)

    def add_tag(self, item_id: int, tag: str) -> ItemTag:
        """Add a tag to an item.

        Args:
            item_id: Item ID
            tag: Tag name

        Returns:
            ItemTag instance
        """
        item_tag = ItemTag(item_id=item_id, tag=tag.lower())
        if self.session:
            self.session.add(item_tag)
            self.session.commit()
            self.session.refresh(item_tag)
        logger.info("tag_added", item_id=item_id, tag=tag)
        return item_tag

    def remove_tag(self, item_id: int, tag: str) -> bool:
        """Remove a tag from an item.

        Args:
            item_id: Item ID
            tag: Tag name

        Returns:
            True if removed, False if not found
        """
        if not self.session:
            return False

        stmt = select(ItemTag).where(and_(ItemTag.item_id == item_id, ItemTag.tag == tag.lower()))
        item_tag = self.session.execute(stmt).scalar_one_or_none()

        if item_tag:
            self.session.delete(item_tag)
            self.session.commit()
            logger.info("tag_removed", item_id=item_id, tag=tag)
            return True
        return False

    def get_item_tags(self, item_id: int) -> list[str]:
        """Get all tags for an item.

        Args:
            item_id: Item ID

        Returns:
            List of tag names
        """
        if not self.session:
            return []

        stmt = select(ItemTag.tag).where(ItemTag.item_id == item_id).order_by(ItemTag.tag)
        return list(self.session.execute(stmt).scalars().all())


class NoteRepository:
    """Repository for ItemNote operations."""

    def __init__(self, session: Optional[Session] = None) -> None:
        """Initialize repository."""
        self.session = session
        self._owns_session = session is None

    def __enter__(self) -> "NoteRepository":
        """Context manager entry."""
        if self._owns_session:
            self.session = get_session().__enter__()
        return self

    def __exit__(self, *args: Any) -> None:
        """Context manager exit."""
        if self._owns_session and self.session:
            self.session.__exit__(*args)

    def add_note(self, item_id: int, note: str) -> ItemNote:
        """Add a note to an item.

        Args:
            item_id: Item ID
            note: Note text

        Returns:
            ItemNote instance
        """
        item_note = ItemNote(item_id=item_id, note=note)
        if self.session:
            self.session.add(item_note)
            self.session.commit()
            self.session.refresh(item_note)
        logger.info("note_added", item_id=item_id, note_id=item_note.id)
        return item_note

    def get_item_notes(self, item_id: int) -> list[ItemNote]:
        """Get all notes for an item.

        Args:
            item_id: Item ID

        Returns:
            List of ItemNote instances
        """
        if not self.session:
            return []

        stmt = select(ItemNote).where(ItemNote.item_id == item_id).order_by(ItemNote.created_at)
        return list(self.session.execute(stmt).scalars().all())

    def update_note(self, note_id: int, note: str) -> Optional[ItemNote]:
        """Update a note.

        Args:
            note_id: Note ID
            note: New note text

        Returns:
            Updated ItemNote instance or None if not found
        """
        if not self.session:
            return None

        item_note = self.session.get(ItemNote, note_id)
        if item_note:
            item_note.note = note
            item_note.updated_at = datetime.utcnow()
            self.session.commit()
            self.session.refresh(item_note)
            logger.info("note_updated", note_id=note_id)
        return item_note

    def delete_note(self, note_id: int) -> bool:
        """Delete a note.

        Args:
            note_id: Note ID

        Returns:
            True if deleted, False if not found
        """
        if not self.session:
            return False

        item_note = self.session.get(ItemNote, note_id)
        if item_note:
            self.session.delete(item_note)
            self.session.commit()
            logger.info("note_deleted", note_id=note_id)
            return True
        return False
