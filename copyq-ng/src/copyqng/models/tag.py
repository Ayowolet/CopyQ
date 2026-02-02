"""Tag model and the many-to-many association table that links tags to clipboard items."""

from sqlalchemy import Table, Column, Integer, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from copyqng.models.base import Base, TimestampMixin

# ---------------------------------------------------------------------------
# Association table  (clipboard_items <-> tags)
# ---------------------------------------------------------------------------
item_tags: Table = Table(
    "item_tags",
    Base.metadata,
    Column("item_id", Integer, ForeignKey("clipboard_items.id", ondelete="CASCADE"), primary_key=True),
    Column("tag_id", Integer, ForeignKey("tags.id", ondelete="CASCADE"), primary_key=True),
)


class Tag(TimestampMixin, Base):
    """A user-defined label that can be applied to one or more clipboard items."""

    __tablename__ = "tags"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False, unique=True)
    color: Mapped[str] = mapped_column(String(20), default="#3498db")  # hex colour string

    # back-ref populated by ClipboardItem.tags
    items: Mapped[list["ClipboardItem"]] = relationship(  # noqa: F821
        "ClipboardItem",
        secondary=item_tags,
        back_populates="tags",
    )
