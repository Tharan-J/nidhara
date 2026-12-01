"""Widen investigation_decisions.resulting_action to TEXT.

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-01 00:00:00.000000
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Alter resulting_action from VARCHAR(128) to TEXT, preserving existing rows."""
    op.alter_column(
        "investigation_decisions",
        "resulting_action",
        existing_type=sa.String(length=128),
        type_=sa.Text(),
        existing_nullable=False,
    )


def downgrade() -> None:
    """Revert resulting_action from TEXT back to VARCHAR(128)."""
    op.alter_column(
        "investigation_decisions",
        "resulting_action",
        existing_type=sa.Text(),
        type_=sa.String(length=128),
        existing_nullable=False,
    )
