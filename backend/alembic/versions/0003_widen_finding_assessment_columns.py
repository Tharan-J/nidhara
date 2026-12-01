"""Widen investigation_findings validity_assessment and consistency_assessment to TEXT.

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-01
"""

from alembic import op
import sqlalchemy as sa

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column(
        "investigation_findings",
        "validity_assessment",
        existing_type=sa.String(length=64),
        type_=sa.Text(),
        existing_nullable=False,
    )
    op.alter_column(
        "investigation_findings",
        "consistency_assessment",
        existing_type=sa.String(length=64),
        type_=sa.Text(),
        existing_nullable=False,
    )


def downgrade() -> None:
    op.alter_column(
        "investigation_findings",
        "consistency_assessment",
        existing_type=sa.Text(),
        type_=sa.String(length=64),
        existing_nullable=False,
    )
    op.alter_column(
        "investigation_findings",
        "validity_assessment",
        existing_type=sa.Text(),
        type_=sa.String(length=64),
        existing_nullable=False,
    )
