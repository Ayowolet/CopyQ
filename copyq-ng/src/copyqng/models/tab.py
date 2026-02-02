"""Tab model — the top-level organisational container for clipboard items."""

from sqlalchemy import String, Text, Integer, Boolean
from sqlalchemy.orm import Mapped, mapped_column, relationship

from copyqng.models.base import Base, TimestampMixin


class Tab(TimestampMixin, Base):
    """A named bucket that holds clipboard items.

    Virtual tabs (``is_virtual=True``) are populated dynamically by
    evaluating ``virtual_query`` rather than storing items directly.
    """

    __tablename__ = "tabs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    display_order: Mapped[int] = mapped_column(Integer, default=0)
    is_virtual: Mapped[bool] = mapped_column(Boolean, default=False)
    virtual_query: Mapped[str | None] = mapped_column(Text, nullable=True)

    items: Mapped[list["ClipboardItem"]] = relationship(  # noqa: F821
        "ClipboardItem", back_populates="tab", cascade="all, delete-orphan"
    )
