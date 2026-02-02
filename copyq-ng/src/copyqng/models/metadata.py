"""Auxiliary models: per-item metadata, saved searches, and the audit log."""

from datetime import datetime, timezone

from sqlalchemy import String, Text, Integer, Boolean, DateTime, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy import UniqueConstraint

from copyqng.models.base import Base, TimestampMixin


class ItemMetadata(TimestampMixin, Base):
    """Arbitrary key/value pair attached to a single clipboard item.

    The combination of ``item_id`` and ``key`` is unique so that every
    metadata dimension is recorded exactly once per item.
    """

    __tablename__ = "item_metadata"
    __table_args__ = (UniqueConstraint("item_id", "key", name="uq_item_metadata_item_key"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    item_id: Mapped[int] = mapped_column(
        ForeignKey("clipboard_items.id", ondelete="CASCADE"), nullable=False, index=True
    )
    key: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    value: Mapped[str] = mapped_column(Text, nullable=False)

    item: Mapped["ClipboardItem"] = relationship("ClipboardItem", back_populates="metadata_entries")  # noqa: F821


class SavedSearch(TimestampMixin, Base):
    """A user-saved search configuration that can be replayed from the UI.

    ``filters_json`` persists an optional JSON-serialised dictionary of
    structured filters (tag list, content-type set, date range, etc.)
    alongside the free-text ``query``.
    """

    __tablename__ = "saved_searches"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)
    query: Mapped[str] = mapped_column(Text, nullable=False)
    filters_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_default: Mapped[bool] = mapped_column(Boolean, default=False)


class AuditLogEntry(Base):
    """Append-only, HMAC-chained audit log entry.

    Each row captures a single action and carries its own ``timestamp``
    rather than using :class:`~copyqng.models.base.TimestampMixin`.  The
    ``signature`` field is an HMAC of the row's data, and
    ``prev_signature`` links back to the preceding row, forming a chain
    that detects tampering.
    """

    __tablename__ = "audit_log"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    action: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    item_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    details: Mapped[str | None] = mapped_column(Text, nullable=True)
    timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=datetime.now(tz=timezone.utc), index=True
    )
    signature: Mapped[str] = mapped_column(String(128), nullable=False)
    prev_signature: Mapped[str | None] = mapped_column(String(128), nullable=True)
