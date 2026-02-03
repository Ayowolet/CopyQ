"""SQLAlchemy database models for CopyQ-NG.

This module defines the database schema for:
- Tabs (clipboard categories)
- Clipboard items (individual clipboard entries)
- Item data (MIME type content for items)
- Item tags (organizational tags)
- Item notes (user annotations)
"""

from datetime import datetime
from typing import Optional

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship
from sqlalchemy.sql import func


class Base(DeclarativeBase):
    """Base class for all database models."""

    pass


class Tab(Base):
    """Tab model representing a clipboard category/collection.

    Tabs organize clipboard items into separate collections.
    Examples: "clipboard", "code", "passwords", "favorites"
    """

    __tablename__ = "tabs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    icon: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    max_items: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    store_items: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    # Relationships
    items: Mapped[list["ClipboardItem"]] = relationship(
        "ClipboardItem", back_populates="tab", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:
        """String representation."""
        return f"<Tab(id={self.id}, name='{self.name}', items={len(self.items)})>"


class ClipboardItem(Base):
    """Clipboard item model representing a single clipboard entry.

    Each item can have multiple MIME type representations (text, HTML, images, etc.)
    and metadata like source application, creation time, etc.
    """

    __tablename__ = "clipboard_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    tab_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("tabs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, index=True
    )
    accessed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    is_pinned: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_favorite: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    source_app: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    source_window_title: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Relationships
    tab: Mapped["Tab"] = relationship("Tab", back_populates="items")
    data: Mapped[list["ItemData"]] = relationship(
        "ItemData", back_populates="item", cascade="all, delete-orphan"
    )
    tags: Mapped[list["ItemTag"]] = relationship(
        "ItemTag", back_populates="item", cascade="all, delete-orphan"
    )
    notes: Mapped[list["ItemNote"]] = relationship(
        "ItemNote", back_populates="item", cascade="all, delete-orphan"
    )

    # Indexes for efficient queries
    __table_args__ = (
        Index("idx_tab_created", "tab_id", "created_at"),
        Index("idx_content_hash", "content_hash"),
    )

    def __repr__(self) -> str:
        """String representation."""
        return f"<ClipboardItem(id={self.id}, tab_id={self.tab_id}, hash={self.content_hash[:8]})>"


class ItemData(Base):
    """Item data model storing MIME type content for clipboard items.

    Each clipboard item can have multiple MIME types (e.g., text/plain, text/html).
    Large data can be stored externally and referenced by path.
    """

    __tablename__ = "item_data"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    item_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("clipboard_items.id", ondelete="CASCADE"), nullable=False, index=True
    )
    mime_type: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    data: Mapped[Optional[bytes]] = mapped_column(LargeBinary, nullable=True)
    external_path: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    is_external: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)

    # Relationships
    item: Mapped["ClipboardItem"] = relationship("ClipboardItem", back_populates="data")

    # Unique constraint: one MIME type per item
    __table_args__ = (
        UniqueConstraint("item_id", "mime_type", name="uq_item_mime"),
        Index("idx_mime_type", "mime_type"),
    )

    def __repr__(self) -> str:
        """String representation."""
        storage = "external" if self.is_external else "inline"
        return (
            f"<ItemData(id={self.id}, mime='{self.mime_type}', size={self.size_bytes}, {storage})>"
        )


class ItemTag(Base):
    """Item tag model for organizing clipboard items.

    Tags allow users to categorize and filter items.
    Examples: "work", "code", "important", "todo"
    """

    __tablename__ = "item_tags"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    item_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("clipboard_items.id", ondelete="CASCADE"), nullable=False, index=True
    )
    tag: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    # Relationships
    item: Mapped["ClipboardItem"] = relationship("ClipboardItem", back_populates="tags")

    # Unique constraint: one tag per item
    __table_args__ = (
        UniqueConstraint("item_id", "tag", name="uq_item_tag"),
        Index("idx_tag", "tag"),
    )

    def __repr__(self) -> str:
        """String representation."""
        return f"<ItemTag(id={self.id}, item_id={self.item_id}, tag='{self.tag}')>"


class ItemNote(Base):
    """Item note model for user annotations on clipboard items.

    Notes allow users to add context, comments, or reminders to items.
    """

    __tablename__ = "item_notes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    item_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("clipboard_items.id", ondelete="CASCADE"), nullable=False, index=True
    )
    note: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    # Relationships
    item: Mapped["ClipboardItem"] = relationship("ClipboardItem", back_populates="notes")

    def __repr__(self) -> str:
        """String representation."""
        note_preview = self.note[:50] + "..." if len(self.note) > 50 else self.note
        return f"<ItemNote(id={self.id}, item_id={self.item_id}, note='{note_preview}')>"
