"""Widen owner_financial_interpretations.independent_corroboration_status to TEXT.

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-01 00:00:00.000000
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Alter independent_corroboration_status from VARCHAR(64) to TEXT, preserving existing rows."""
    op.alter_column(
        "owner_financial_interpretations",
        "independent_corroboration_status",
        existing_type=sa.String(length=64),
        type_=sa.Text(),
        existing_nullable=False,
    )


def downgrade() -> None:
    """Revert independent_corroboration_status from TEXT back to VARCHAR(64)."""
    op.alter_column(
        "owner_financial_interpretations",
        "independent_corroboration_status",
        existing_type=sa.Text(),
        type_=sa.String(length=64),
        existing_nullable=False,
    )
