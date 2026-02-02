"""Declarative base and shared timestamp mixin for all ORM models."""

from datetime import datetime, timezone

from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    """Root declarative base shared by every model in copyqng."""


class TimestampMixin:
    """Adds ``created_at`` and ``updated_at`` columns to any model that uses it."""

    created_at: Mapped[datetime] = mapped_column(
        default=datetime.now(tz=timezone.utc),
    )
    updated_at: Mapped[datetime] = mapped_column(
        default=datetime.now(tz=timezone.utc),
        onupdate=datetime.now(tz=timezone.utc),
    )
