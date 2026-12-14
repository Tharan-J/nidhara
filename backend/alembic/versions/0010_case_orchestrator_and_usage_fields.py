"""Add CaseExecutionRecord and extended LLMUsageRecord tracking columns.

Revision ID: 0010
Revises: 0009
Create Date: 2026-12-05 00:00:00.000000
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB


revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None


def _jsonb() -> sa.JSON:
    return JSONB().with_variant(sa.JSON(), "sqlite")


def upgrade() -> None:
    """Add execution/component/status/cached_tokens to llm_usage_records and create case_executions."""
    bind = op.get_bind()
    existing_cols = {c["name"] for c in sa.inspect(bind).get_columns("llm_usage_records")}
    if "execution_id" not in existing_cols:
        op.add_column("llm_usage_records", sa.Column("execution_id", sa.String(length=128), nullable=True))
    if "component" not in existing_cols:
        op.add_column("llm_usage_records", sa.Column("component", sa.String(length=128), nullable=True))
    if "request_id" not in existing_cols:
        op.add_column("llm_usage_records", sa.Column("request_id", sa.String(length=128), nullable=True))
    if "status" not in existing_cols:
        op.add_column(
            "llm_usage_records",
            sa.Column("status", sa.String(length=32), nullable=False, server_default="SUCCESS"),
        )
    if "cached_tokens" not in existing_cols:
        op.add_column(
            "llm_usage_records",
            sa.Column("cached_tokens", sa.Integer(), nullable=False, server_default="0"),
        )
    existing_indexes = {i["name"] for i in sa.inspect(bind).get_indexes("llm_usage_records")}
    if "ix_llm_usage_records_execution_id" not in existing_indexes:
        op.create_index("ix_llm_usage_records_execution_id", "llm_usage_records", ["execution_id"])

    op.create_table(
        "case_executions",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("execution_id", sa.String(length=128), nullable=False),
        sa.Column("case_id", sa.String(length=128), nullable=False),
        sa.Column("business_id", sa.String(length=128), nullable=False),
        sa.Column("graph_version", sa.String(length=64), nullable=False),
        sa.Column("verification_id", sa.String(length=128), nullable=True),
        sa.Column("overall_status", sa.String(length=32), nullable=False, server_default="RUNNING"),
        sa.Column("business_understanding_status", sa.String(length=32), nullable=False, server_default="PENDING"),
        sa.Column("investigation_status", sa.String(length=32), nullable=False, server_default="PENDING"),
        sa.Column("financial_appraisal_status", sa.String(length=32), nullable=False, server_default="PENDING"),
        sa.Column("scheme_evaluation_status", sa.String(length=32), nullable=False, server_default="PENDING"),
        sa.Column("bravest_verification_status", sa.String(length=32), nullable=False, server_default="NOT_REQUESTED"),
        sa.Column("initial_version_id", sa.String(length=128), nullable=True),
        sa.Column("updated_version_id", sa.String(length=128), nullable=True),
        sa.Column("initial_dossier_id", sa.String(length=128), nullable=True),
        sa.Column("updated_dossier_id", sa.String(length=128), nullable=True),
        sa.Column("clarification_ids_json", _jsonb(), nullable=False),
        sa.Column("errors_json", _jsonb(), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["case_id"], ["case_assessments.case_id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("execution_id"),
    )
    op.create_index("ix_case_executions_execution_id", "case_executions", ["execution_id"])
    op.create_index("ix_case_executions_case_id", "case_executions", ["case_id"])
    op.create_index("ix_case_executions_business_id", "case_executions", ["business_id"])


def downgrade() -> None:
    """Drop case_executions and extended llm_usage_records columns."""
    op.drop_table("case_executions")
    op.drop_index("ix_llm_usage_records_execution_id", table_name="llm_usage_records")
    op.drop_column("llm_usage_records", "cached_tokens")
    op.drop_column("llm_usage_records", "status")
    op.drop_column("llm_usage_records", "request_id")
    op.drop_column("llm_usage_records", "component")
    op.drop_column("llm_usage_records", "execution_id")
