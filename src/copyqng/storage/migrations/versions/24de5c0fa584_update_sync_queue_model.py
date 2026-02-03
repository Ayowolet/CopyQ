"""update_sync_queue_model

Revision ID: 24de5c0fa584
Revises: 818cf8dec56f
Create Date: 2026-02-03 08:12:51.570509

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "24de5c0fa584"
down_revision: Union[str, Sequence[str], None] = "818cf8dec56f"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema - recreate sync_queue table for SQLite compatibility."""
    # SQLite doesn't support ALTER COLUMN for type changes
    # So we need to recreate the table

    # Create new sync_queue table with updated schema
    op.create_table(
        "sync_queue_new",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("operation", sa.String(length=20), nullable=False),
        sa.Column("entity_type", sa.String(length=20), nullable=False),
        sa.Column("entity_id", sa.String(length=36), nullable=False),
        sa.Column("device_id", sa.String(length=64), nullable=True),
        sa.Column("priority", sa.Integer(), server_default="2", nullable=False),
        sa.Column(
            "scheduled_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("(CURRENT_TIMESTAMP)"),
            nullable=False,
        ),
        sa.Column("retry_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("max_retries", sa.Integer(), server_default="5", nullable=False),
        sa.Column("next_retry_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("status", sa.String(length=20), server_default="pending", nullable=False),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("payload", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("(CURRENT_TIMESTAMP)"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("(CURRENT_TIMESTAMP)"),
            nullable=False,
        ),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
    )

    # Create indexes on new table
    op.create_index(op.f("ix_sync_queue_new_device_id"), "sync_queue_new", ["device_id"])
    op.create_index(op.f("ix_sync_queue_new_entity_id"), "sync_queue_new", ["entity_id"])
    op.create_index(op.f("ix_sync_queue_new_operation"), "sync_queue_new", ["operation"])
    op.create_index(op.f("ix_sync_queue_new_priority"), "sync_queue_new", ["priority"])
    op.create_index(op.f("ix_sync_queue_new_scheduled_at"), "sync_queue_new", ["scheduled_at"])
    op.create_index(op.f("ix_sync_queue_new_status"), "sync_queue_new", ["status"])

    # Create composite indexes
    op.execute(
        "CREATE INDEX idx_queue_priority_scheduled_new ON sync_queue_new (priority, scheduled_at)"
    )
    op.execute(
        "CREATE INDEX idx_queue_status_entity_new ON sync_queue_new (status, entity_type, entity_id)"
    )

    # Note: We don't copy data from old table because the schema has changed significantly
    # (id and entity_id changed from INTEGER to String/UUID)
    # The old queue data is not critical and can be discarded

    # Drop old table
    op.drop_table("sync_queue")

    # Rename new table to sync_queue
    op.rename_table("sync_queue_new", "sync_queue")

    # Rename indexes
    op.execute("DROP INDEX IF EXISTS ix_sync_queue_new_device_id")
    op.execute("DROP INDEX IF EXISTS ix_sync_queue_new_entity_id")
    op.execute("DROP INDEX IF EXISTS ix_sync_queue_new_operation")
    op.execute("DROP INDEX IF EXISTS ix_sync_queue_new_priority")
    op.execute("DROP INDEX IF EXISTS ix_sync_queue_new_scheduled_at")
    op.execute("DROP INDEX IF EXISTS ix_sync_queue_new_status")
    op.execute("DROP INDEX IF EXISTS idx_queue_priority_scheduled_new")
    op.execute("DROP INDEX IF EXISTS idx_queue_status_entity_new")

    # Recreate indexes with correct names
    op.create_index(op.f("ix_sync_queue_device_id"), "sync_queue", ["device_id"])
    op.create_index(op.f("ix_sync_queue_entity_id"), "sync_queue", ["entity_id"])
    op.create_index(op.f("ix_sync_queue_operation"), "sync_queue", ["operation"])
    op.create_index(op.f("ix_sync_queue_priority"), "sync_queue", ["priority"])
    op.create_index(op.f("ix_sync_queue_scheduled_at"), "sync_queue", ["scheduled_at"])
    op.create_index(op.f("ix_sync_queue_status"), "sync_queue", ["status"])

    # Create composite indexes
    op.execute(
        "CREATE INDEX idx_queue_priority_scheduled ON sync_queue (priority, scheduled_at)"
    )
    op.execute(
        "CREATE INDEX idx_queue_status_entity ON sync_queue (status, entity_type, entity_id)"
    )


def downgrade() -> None:
    """Downgrade schema - restore original sync_queue table."""
    # Create old sync_queue table
    op.create_table(
        "sync_queue_old",
        sa.Column("id", sa.INTEGER(), primary_key=True, autoincrement=True),
        sa.Column("operation_type", sa.VARCHAR(length=20), nullable=False),
        sa.Column("entity_type", sa.VARCHAR(length=20), nullable=False),
        sa.Column("entity_id", sa.INTEGER(), nullable=False),
        sa.Column("priority", sa.INTEGER(), server_default="5", nullable=False),
        sa.Column(
            "scheduled_at",
            sa.DATETIME(),
            server_default=sa.text("(CURRENT_TIMESTAMP)"),
            nullable=False,
        ),
        sa.Column("retry_count", sa.INTEGER(), server_default="0", nullable=False),
        sa.Column("max_retries", sa.INTEGER(), server_default="5", nullable=False),
        sa.Column("next_retry_at", sa.DATETIME(), nullable=True),
        sa.Column("status", sa.VARCHAR(length=20), server_default="pending", nullable=False),
        sa.Column("error_message", sa.TEXT(), nullable=True),
        sa.Column("payload", sa.TEXT(), nullable=True),
        sa.Column(
            "created_at", sa.DATETIME(), server_default=sa.text("(CURRENT_TIMESTAMP)"), nullable=False
        ),
        sa.Column("processed_at", sa.DATETIME(), nullable=True),
    )

    # Create indexes
    op.create_index("ix_sync_queue_entity_id_old", "sync_queue_old", ["entity_id"])
    op.create_index("ix_sync_queue_operation_type_old", "sync_queue_old", ["operation_type"])
    op.create_index("ix_sync_queue_priority_old", "sync_queue_old", ["priority"])
    op.create_index("ix_sync_queue_scheduled_at_old", "sync_queue_old", ["scheduled_at"])
    op.create_index("ix_sync_queue_status_old", "sync_queue_old", ["status"])

    # Create composite indexes
    op.execute(
        "CREATE INDEX idx_queue_priority_scheduled_old ON sync_queue_old (priority, scheduled_at)"
    )
    op.execute(
        "CREATE INDEX idx_queue_status_entity_old ON sync_queue_old (status, entity_type, entity_id)"
    )

    # Drop current table
    op.drop_table("sync_queue")

    # Rename old table
    op.rename_table("sync_queue_old", "sync_queue")

    # Rename indexes
    op.execute("DROP INDEX IF EXISTS ix_sync_queue_entity_id_old")
    op.execute("DROP INDEX IF EXISTS ix_sync_queue_operation_type_old")
    op.execute("DROP INDEX IF EXISTS ix_sync_queue_priority_old")
    op.execute("DROP INDEX IF EXISTS ix_sync_queue_scheduled_at_old")
    op.execute("DROP INDEX IF EXISTS ix_sync_queue_status_old")
    op.execute("DROP INDEX IF EXISTS idx_queue_priority_scheduled_old")
    op.execute("DROP INDEX IF EXISTS idx_queue_status_entity_old")

    # Recreate with correct names
    op.create_index(op.f("ix_sync_queue_entity_id"), "sync_queue", ["entity_id"])
    op.create_index(op.f("ix_sync_queue_operation_type"), "sync_queue", ["operation_type"])
    op.create_index(op.f("ix_sync_queue_priority"), "sync_queue", ["priority"])
    op.create_index(op.f("ix_sync_queue_scheduled_at"), "sync_queue", ["scheduled_at"])
    op.create_index(op.f("ix_sync_queue_status"), "sync_queue", ["status"])

    # Create composite indexes
    op.execute(
        "CREATE INDEX idx_queue_priority_scheduled ON sync_queue (priority, scheduled_at)"
    )
    op.execute(
        "CREATE INDEX idx_queue_status_entity ON sync_queue (status, entity_type, entity_id)"
    )
