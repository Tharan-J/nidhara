"""Add verification/task/thread tracking and dedup constraints for multi-clarification.

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-01 00:00:00.000000
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Add nullable verification/task/thread/dedup columns and unique indexes."""
    op.add_column(
        "clarification_requests",
        sa.Column("verification_id", sa.String(length=128), nullable=True),
    )
    op.add_column(
        "clarification_requests",
        sa.Column("task_id", sa.String(length=128), nullable=True),
    )
    op.add_column(
        "clarification_requests",
        sa.Column("thread_id", sa.String(length=128), nullable=True),
    )
    op.add_column(
        "clarification_requests",
        sa.Column("dedup_key", sa.String(length=128), nullable=True),
    )
    op.create_index(
        "ix_clarification_requests_verification_id",
        "clarification_requests",
        ["verification_id"],
    )
    op.create_index(
        "ix_clarification_requests_task_id",
        "clarification_requests",
        ["task_id"],
    )
    op.create_index(
        "ix_clarification_requests_thread_id",
        "clarification_requests",
        ["thread_id"],
    )
    op.create_index(
        "ix_clarification_requests_dedup_key",
        "clarification_requests",
        ["dedup_key"],
    )
    op.create_index(
        "uq_pending_clarification_dedup",
        "clarification_requests",
        ["dedup_key"],
        unique=True,
        postgresql_where=sa.text("status = 'PENDING' AND dedup_key IS NOT NULL"),
        sqlite_where=sa.text("status = 'PENDING' AND dedup_key IS NOT NULL"),
    )
    op.create_index(
        "uq_owner_responses_clarification_id",
        "owner_responses",
        ["clarification_id"],
        unique=True,
    )


def downgrade() -> None:
    """Remove multi-clarification tracking columns and unique indexes."""
    op.drop_index("uq_owner_responses_clarification_id", table_name="owner_responses")
    op.drop_index("uq_pending_clarification_dedup", table_name="clarification_requests")
    op.drop_index("ix_clarification_requests_dedup_key", table_name="clarification_requests")
    op.drop_index("ix_clarification_requests_thread_id", table_name="clarification_requests")
    op.drop_index("ix_clarification_requests_task_id", table_name="clarification_requests")
    op.drop_index("ix_clarification_requests_verification_id", table_name="clarification_requests")
    op.drop_column("clarification_requests", "dedup_key")
    op.drop_column("clarification_requests", "thread_id")
    op.drop_column("clarification_requests", "task_id")
    op.drop_column("clarification_requests", "verification_id")
