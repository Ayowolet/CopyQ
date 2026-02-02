"""Initial schema – all tables for the CopyQ-NG data layer.

Revision ID: 0001_initial
Revises: (none)
Create Date: 2026-02-02

This migration creates every table and index that the application models
define.  The ``downgrade()`` function drops them in reverse order so that
foreign-key constraints are never violated.
"""

from alembic import op
import sqlalchemy as sa


# ---------------------------------------------------------------------------
# Alembic metadata
# ---------------------------------------------------------------------------
revision: str = "0001_initial"
down_revision: str | None = None
branch_labels: str | tuple[str, ...] | None = None
depends_on: str | tuple[str, ...] | None = None


# ---------------------------------------------------------------------------
# upgrade – create tables and indexes
# ---------------------------------------------------------------------------


def upgrade() -> None:
    """Create all CopyQ-NG tables and associated indexes."""

    # ---------------------------------------------------------- tabs
    op.create_table(
        "tabs",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("display_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("is_virtual", sa.Boolean(), nullable=False, server_default=sa.text("0")),
        sa.Column("virtual_query", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name", name="uq_tabs_name"),
    )

    # ------------------------------------------------------ clipboard_items
    op.create_table(
        "clipboard_items",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("content_type", sa.String(length=50), nullable=False, server_default="text"),
        sa.Column("source_app", sa.String(length=255), nullable=True),
        sa.Column("content_hash", sa.String(length=64), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("tab_id", sa.Integer(), sa.ForeignKey("tabs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("is_pinned", sa.Boolean(), nullable=False, server_default=sa.text("0")),
        sa.Column("is_favourite", sa.Boolean(), nullable=False, server_default=sa.text("0")),
        sa.Column("is_encrypted", sa.Boolean(), nullable=False, server_default=sa.text("0")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("content_hash", name="uq_clipboard_items_content_hash"),
    )

    # ----------------------------------------------------------- tags
    op.create_table(
        "tags",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("color", sa.String(length=20), nullable=False, server_default="#3498db"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name", name="uq_tags_name"),
    )

    # -------------------------------------------------------- item_tags  (M:N)
    op.create_table(
        "item_tags",
        sa.Column("item_id", sa.Integer(), sa.ForeignKey("clipboard_items.id", ondelete="CASCADE"), nullable=False),
        sa.Column("tag_id", sa.Integer(), sa.ForeignKey("tags.id", ondelete="CASCADE"), nullable=False),
        sa.PrimaryKeyConstraint("item_id", "tag_id"),
    )

    # --------------------------------------------------- item_metadata
    op.create_table(
        "item_metadata",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("item_id", sa.Integer(), sa.ForeignKey("clipboard_items.id", ondelete="CASCADE"), nullable=False),
        sa.Column("key", sa.String(length=100), nullable=False),
        sa.Column("value", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("item_id", "key", name="uq_item_metadata_item_key"),
    )

    # --------------------------------------------------- saved_searches
    op.create_table(
        "saved_searches",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("query", sa.Text(), nullable=False),
        sa.Column("filters_json", sa.Text(), nullable=True),
        sa.Column("is_default", sa.Boolean(), nullable=False, server_default=sa.text("0")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name", name="uq_saved_searches_name"),
    )

    # ------------------------------------------------------ audit_log
    op.create_table(
        "audit_log",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("action", sa.String(length=50), nullable=False),
        sa.Column("item_id", sa.Integer(), nullable=True),
        sa.Column("details", sa.Text(), nullable=True),
        sa.Column("timestamp", sa.DateTime(timezone=True), nullable=False),
        sa.Column("signature", sa.String(length=128), nullable=False),
        sa.Column("prev_signature", sa.String(length=128), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )

    # ==============================================================
    # Indexes
    # ==============================================================

    # --- clipboard_items indexes
    op.create_index("ix_clipboard_items_content_type", "clipboard_items", ["content_type"])
    op.create_index("ix_clipboard_items_source_app", "clipboard_items", ["source_app"])
    op.create_index("ix_clipboard_items_content_hash", "clipboard_items", ["content_hash"], unique=True)
    op.create_index("ix_clipboard_items_size_bytes", "clipboard_items", ["size_bytes"])
    op.create_index("ix_clipboard_items_tab_id", "clipboard_items", ["tab_id"])

    # --- item_metadata indexes
    op.create_index("ix_item_metadata_item_id", "item_metadata", ["item_id"])
    op.create_index("ix_item_metadata_key", "item_metadata", ["key"])

    # --- audit_log indexes
    op.create_index("ix_audit_log_action", "audit_log", ["action"])
    op.create_index("ix_audit_log_item_id", "audit_log", ["item_id"])
    op.create_index("ix_audit_log_timestamp", "audit_log", ["timestamp"])


# ---------------------------------------------------------------------------
# downgrade – drop everything in reverse dependency order
# ---------------------------------------------------------------------------


def downgrade() -> None:
    """Drop all CopyQ-NG tables and indexes in reverse creation order."""

    # --- audit_log indexes & table
    op.drop_index("ix_audit_log_timestamp", table_name="audit_log")
    op.drop_index("ix_audit_log_item_id", table_name="audit_log")
    op.drop_index("ix_audit_log_action", table_name="audit_log")
    op.drop_table("audit_log")

    # --- saved_searches
    op.drop_table("saved_searches")

    # --- item_metadata indexes & table
    op.drop_index("ix_item_metadata_key", table_name="item_metadata")
    op.drop_index("ix_item_metadata_item_id", table_name="item_metadata")
    op.drop_table("item_metadata")

    # --- item_tags  (association — no extra indexes)
    op.drop_table("item_tags")

    # --- tags
    op.drop_table("tags")

    # --- clipboard_items indexes & table
    op.drop_index("ix_clipboard_items_tab_id", table_name="clipboard_items")
    op.drop_index("ix_clipboard_items_size_bytes", table_name="clipboard_items")
    op.drop_index("ix_clipboard_items_content_hash", table_name="clipboard_items")
    op.drop_index("ix_clipboard_items_source_app", table_name="clipboard_items")
    op.drop_index("ix_clipboard_items_content_type", table_name="clipboard_items")
    op.drop_table("clipboard_items")

    # --- tabs
    op.drop_table("tabs")
