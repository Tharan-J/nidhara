"""Add unique idempotency_key to case_executions for synchronous idempotency.

Revision ID: 0011
Revises: 0010
Create Date: 2026-12-06 00:00:00.000000
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Add nullable unique idempotency_key column to case_executions."""
    op.add_column("case_executions", sa.Column("idempotency_key", sa.String(length=128), nullable=True))
    op.create_index("ix_case_executions_idempotency_key", "case_executions", ["idempotency_key"], unique=True)


def downgrade() -> None:
    """Drop idempotency_key from case_executions."""
    op.drop_index("ix_case_executions_idempotency_key", table_name="case_executions")
    op.drop_column("case_executions", "idempotency_key")
