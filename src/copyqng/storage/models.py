"""SQLAlchemy database models for CopyQ-NG.

This module defines the database schema for:
- Tabs (clipboard categories)
- Clipboard items (individual clipboard entries)
- Item data (MIME type content for items)
- Item tags (organizational tags)
- Item notes (user annotations)
- Sync support (devices, config, queue, history, metrics)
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


class SyncStateMixin:
    """Mixin for sync state tracking on models.

    Adds sync-related fields to Tab and ClipboardItem models for
    cloud synchronization, conflict resolution, and state management.
    """

    # Sync status
    sync_status: Mapped[str] = mapped_column(
        String(20),
        default="pending",
        nullable=False,
        index=True,
    )  # pending, syncing, synced, conflict, error

    # Versioning
    sync_version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    device_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, index=True)

    # Vector clock for conflict resolution (JSON-encoded)
    vector_clock: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Timestamps
    local_modified_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
        index=True,
    )
    server_synced_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        index=True,
    )

    # Error tracking
    sync_error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    sync_retry_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    # Deletion tracking (tombstone records)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    deleted_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)


class Tab(Base, SyncStateMixin):
    """Tab model representing a clipboard category/collection.

    Tabs organize clipboard items into separate collections.
    Examples: "clipboard", "code", "passwords", "favorites"

    Includes sync state tracking via SyncStateMixin.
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
    sync_config: Mapped[Optional["SyncConfig"]] = relationship(
        "SyncConfig", back_populates="tab", uselist=False, cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:
        """String representation."""
        return f"<Tab(id={self.id}, name='{self.name}', items={len(self.items)})>"


class ClipboardItem(Base, SyncStateMixin):
    """Clipboard item model representing a single clipboard entry.

    Each item can have multiple MIME type representations (text, HTML, images, etc.)
    and metadata like source application, creation time, etc.

    Includes sync state tracking via SyncStateMixin.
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


# =============================================================================
# Sync-Related Models
# =============================================================================


class SyncDevice(Base):
    """Sync device model representing a device in the sync network.

    Tracks all devices that participate in synchronization for conflict
    resolution and device management.
    """

    __tablename__ = "sync_devices"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    device_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    device_name: Mapped[str] = mapped_column(String(255), nullable=False)
    device_type: Mapped[str] = mapped_column(String(50), nullable=False)  # desktop, mobile, etc.
    public_key: Mapped[str] = mapped_column(Text, nullable=False)  # For device authentication
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    is_current_device: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    def __repr__(self) -> str:
        """String representation."""
        return f"<SyncDevice(id={self.id}, device_id='{self.device_id}', name='{self.device_name}')>"


class SyncConfig(Base):
    """Sync configuration per tab for selective sync.

    Allows users to configure which tabs sync and how they sync.
    """

    __tablename__ = "sync_configs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    tab_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("tabs.id", ondelete="CASCADE"), nullable=False, unique=True
    )

    # Selective sync settings
    sync_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    sync_direction: Mapped[str] = mapped_column(
        String(20), default="bidirectional", nullable=False
    )  # bidirectional, upload_only, download_only

    # Sync rules
    max_item_size: Mapped[Optional[int]] = mapped_column(
        Integer, nullable=True
    )  # Max size in bytes
    exclude_patterns: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # JSON array

    # Relationship
    tab: Mapped["Tab"] = relationship("Tab", back_populates="sync_config")

    def __repr__(self) -> str:
        """String representation."""
        return (
            f"<SyncConfig(id={self.id}, tab_id={self.tab_id}, "
            f"enabled={self.sync_enabled}, direction='{self.sync_direction}')>"
        )


class SyncQueueItem(Base):
    """Sync queue item for priority-based sync operations.

    Maintains a persistent queue of sync operations with priority,
    retry logic, and exponential backoff.
    """

    __tablename__ = "sync_queue"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)  # UUID

    # Operation metadata
    operation: Mapped[str] = mapped_column(
        String(20), nullable=False, index=True
    )  # create, update, delete
    entity_type: Mapped[str] = mapped_column(String(20), nullable=False)  # tab, item
    entity_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)  # UUID
    device_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, index=True)

    # Priority and scheduling
    priority: Mapped[int] = mapped_column(
        Integer, default=2, nullable=False, index=True
    )  # 1=HIGH, 2=NORMAL, 3=LOW
    scheduled_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, index=True
    )

    # Retry logic
    retry_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    max_retries: Mapped[int] = mapped_column(Integer, default=5, nullable=False)
    next_retry_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    # Status tracking
    status: Mapped[str] = mapped_column(
        String(20), default="pending", nullable=False, index=True
    )  # pending, processing, completed, failed
    last_error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Payload (JSON-encoded operation data)
    payload: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Timestamps
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    # Composite indexes for efficient queries
    __table_args__ = (
        Index("idx_queue_priority_scheduled", "priority", "scheduled_at"),
        Index("idx_queue_status_entity", "status", "entity_type", "entity_id"),
    )

    def __repr__(self) -> str:
        """String representation."""
        return (
            f"<SyncQueueItem(id={self.id}, operation='{self.operation}', "
            f"entity='{self.entity_type}:{self.entity_id}', priority={self.priority}, "
            f"status='{self.status}')>"
        )


class SyncHistory(Base):
    """Sync history model for rollback capability.

    Stores snapshots of entities before sync operations to enable
    rollback to previous states.
    """

    __tablename__ = "sync_history"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    # Operation details
    operation_type: Mapped[str] = mapped_column(String(20), nullable=False)  # create, update, delete
    entity_type: Mapped[str] = mapped_column(String(20), nullable=False)  # tab, item
    entity_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)

    # Snapshot data (JSON-encoded entity state before operation)
    snapshot_data: Mapped[str] = mapped_column(Text, nullable=False)

    # Sync metadata
    device_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    sync_version: Mapped[int] = mapped_column(Integer, nullable=False)

    # Timestamps
    synced_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, index=True
    )

    # Checksum for verification (SHA-256 of snapshot_data)
    checksum: Mapped[str] = mapped_column(String(64), nullable=False)

    __table_args__ = (Index("idx_history_entity", "entity_type", "entity_id", "synced_at"),)

    def __repr__(self) -> str:
        """String representation."""
        return (
            f"<SyncHistory(id={self.id}, operation='{self.operation_type}', "
            f"entity='{self.entity_type}:{self.entity_id}', "
            f"version={self.sync_version}, synced_at={self.synced_at.isoformat()})>"
        )


class SyncMetrics(Base):
    """Sync metrics model for analytics and monitoring.

    Tracks metrics for each sync session including operations,
    data transfer, errors, and performance.
    """

    __tablename__ = "sync_metrics"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    # Session metadata
    session_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    device_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)

    # Operation statistics
    operations_total: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    operations_success: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    operations_failed: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    # Data transfer statistics (in bytes)
    bytes_uploaded: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    bytes_downloaded: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    # Timing (duration in milliseconds)
    sync_duration_ms: Mapped[int] = mapped_column(Integer, nullable=False)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    completed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, index=True
    )

    # Error tracking
    error_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    conflict_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    def __repr__(self) -> str:
        """String representation."""
        return (
            f"<SyncMetrics(id={self.id}, session_id='{self.session_id}', "
            f"operations={self.operations_success}/{self.operations_total}, "
            f"duration={self.sync_duration_ms}ms, "
            f"data={self.bytes_uploaded + self.bytes_downloaded} bytes)>"
        )
