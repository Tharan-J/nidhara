"""Add scheme_catalogue table for PostgreSQL-backed Scheme Intelligence.

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-05 00:00:00.000000
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB


revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


def _jsonb() -> sa.JSON:
    return JSONB().with_variant(sa.JSON(), "sqlite")


def upgrade() -> None:
    """Create scheme_catalogue table with indexes and uniqueness constraint."""
    op.create_table(
        "scheme_catalogue",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("scheme_code", sa.String(length=64), nullable=False),
        sa.Column("scheme_name", sa.String(length=256), nullable=False),
        sa.Column("government_level", sa.String(length=32), nullable=False),
        sa.Column("implementing_agency", sa.Text(), nullable=False),
        sa.Column("scheme_type", sa.String(length=128), nullable=False),
        sa.Column("geography", sa.String(length=128), nullable=False),
        sa.Column("eligible_sectors", sa.Text(), nullable=False),
        sa.Column("business_stage", sa.String(length=128), nullable=False),
        sa.Column("beneficiary_type", sa.Text(), nullable=False),
        sa.Column("project_cost_min_inr", sa.Numeric(18, 2), nullable=True),
        sa.Column("project_cost_max_inr", sa.Numeric(18, 2), nullable=True),
        sa.Column("credit_facility_max_inr", sa.Numeric(18, 2), nullable=True),
        sa.Column("credit_facility_max_raw", sa.Text(), nullable=True),
        sa.Column("subsidy_rate_min_pct", sa.Numeric(6, 2), nullable=True),
        sa.Column("subsidy_rate_max_pct", sa.Numeric(6, 2), nullable=True),
        sa.Column("subsidy_rate_raw", sa.Text(), nullable=True),
        sa.Column("subsidy_cap_inr", sa.Numeric(18, 2), nullable=True),
        sa.Column("interest_subvention_pct", sa.Numeric(6, 2), nullable=True),
        sa.Column("interest_subvention_raw", sa.Text(), nullable=True),
        sa.Column("collateral_rule", sa.Text(), nullable=False),
        sa.Column("who_applies", sa.Text(), nullable=False),
        sa.Column("application_procedure", sa.Text(), nullable=False, server_default=""),
        sa.Column("eligibility_rules_json", _jsonb(), nullable=False),
        sa.Column("project_cost_limits_json", _jsonb(), nullable=False),
        sa.Column("required_documents_json", _jsonb(), nullable=False),
        sa.Column("official_source_url", sa.Text(), nullable=False),
        sa.Column("supporting_source_url", sa.Text(), nullable=True),
        sa.Column("source_notes", sa.Text(), nullable=False, server_default=""),
        sa.Column("source_status", sa.String(length=64), nullable=False),
        sa.Column("review_required", sa.Text(), nullable=False, server_default=""),
        sa.Column("researched_on", sa.String(length=32), nullable=False),
        sa.Column("catalogue_version", sa.String(length=32), nullable=False),
        sa.Column("rule_version", sa.String(length=32), nullable=False, server_default="1.0"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("scheme_code"),
    )
    op.create_index("ix_scheme_catalogue_scheme_code", "scheme_catalogue", ["scheme_code"])
    op.create_index("ix_scheme_catalogue_government_level", "scheme_catalogue", ["government_level"])
    op.create_index("ix_scheme_catalogue_geography", "scheme_catalogue", ["geography"])
    op.create_index("ix_scheme_catalogue_is_active", "scheme_catalogue", ["is_active"])


def downgrade() -> None:
    """Drop scheme_catalogue table."""
    op.drop_table("scheme_catalogue")
