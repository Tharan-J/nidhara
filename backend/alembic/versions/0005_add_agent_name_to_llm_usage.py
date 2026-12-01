"""Add agent_name to llm_usage_records for accurate per-agent token attribution.

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-01 00:00:00.000000
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Add agent_name column to llm_usage_records, preserving existing rows."""
    op.add_column(
        "llm_usage_records",
        sa.Column(
            "agent_name",
            sa.String(length=64),
            nullable=False,
            server_default="unknown",
        ),
    )
    op.create_index(
        "ix_llm_usage_records_agent_name",
        "llm_usage_records",
        ["agent_name"],
        unique=False,
    )


def downgrade() -> None:
    """Remove agent_name column and index from llm_usage_records."""
    op.drop_index("ix_llm_usage_records_agent_name", table_name="llm_usage_records")
    op.drop_column("llm_usage_records", "agent_name")
