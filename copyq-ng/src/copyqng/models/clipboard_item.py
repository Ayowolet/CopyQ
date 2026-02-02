"""ClipboardItem model and the ContentType enumeration."""

import enum

from sqlalchemy import String, Text, Integer, Boolean, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship

from copyqng.models.base import Base, TimestampMixin
from copyqng.models.tag import item_tags  # association table


class ContentType(str, enum.Enum):
    """Semantic categories that the application can assign to clipboard content."""

    TEXT = "text"
    CODE = "code"
    URL = "url"
    EMAIL = "email"
    PHONE = "phone"
    ADDRESS = "address"
    CREDENTIAL = "credential"
    IMAGE = "image"
    OTHER = "other"


class ClipboardItem(TimestampMixin, Base):
    """A single entry in the clipboard history, belonging to exactly one tab."""

    __tablename__ = "clipboard_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    content_type: Mapped[str] = mapped_column(
        String(50), default=ContentType.TEXT.value, index=True
    )
    source_app: Mapped[str | None] = mapped_column(String(255), nullable=True, index=True)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True, unique=True)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    tab_id: Mapped[int] = mapped_column(
        ForeignKey("tabs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    is_pinned: Mapped[bool] = mapped_column(Boolean, default=False)
    is_favourite: Mapped[bool] = mapped_column(Boolean, default=False)
    is_encrypted: Mapped[bool] = mapped_column(Boolean, default=False)

    # ---------------------------------------------------------------------------
    # Relationships
    # ---------------------------------------------------------------------------
    tab: Mapped["Tab"] = relationship("Tab", back_populates="items")  # noqa: F821
    tags: Mapped[list["Tag"]] = relationship(  # noqa: F821
        "Tag", secondary=item_tags, back_populates="items"
    )
    metadata_entries: Mapped[list["ItemMetadata"]] = relationship(  # noqa: F821
        "ItemMetadata", back_populates="item", cascade="all, delete-orphan"
    )
