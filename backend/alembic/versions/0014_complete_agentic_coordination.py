"""Add AgentTaskRecord, RawDocumentUnderstanding persistence, fact correction provenance, and Case staleness.

Revision ID: 0014
Revises: 0013
Create Date: 2026-12-07 01:00:00.000000
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0014"
down_revision = "0013"
branch_labels = None
depends_on = None

_JSONB = postgresql.JSONB(astext_type=sa.Text()).with_variant(sa.JSON(), "sqlite")


def upgrade() -> None:
    """Apply Phase 1 schema extensions and create agent_tasks."""
    op.add_column(
        "case_assessments",
        sa.Column("is_stale", sa.Boolean(), server_default=sa.text("false"), nullable=False),
    )
    op.add_column("case_assessments", sa.Column("stale_reason", sa.Text(), nullable=True))
    op.add_column("case_assessments", sa.Column("profile_version_hash", sa.String(length=64), nullable=True))
    op.add_column("case_assessment_versions", sa.Column("profile_version_hash", sa.String(length=64), nullable=True))

    op.add_column("business_profile_facts", sa.Column("corrected_by_subject_id", sa.String(length=128), nullable=True))
    op.add_column("business_profile_facts", sa.Column("correction_reason", sa.Text(), nullable=True))
    op.add_column(
        "business_profile_facts",
        sa.Column("affected_record_ids_json", _JSONB, server_default=sa.text("'[]'::jsonb"), nullable=False),
    )

    op.add_column("intake_documents", sa.Column("raw_understanding_json", _JSONB, nullable=True))
    op.add_column(
        "intake_documents",
        sa.Column("interpretation_status", sa.String(length=32), server_default="PENDING", nullable=False),
    )
    op.create_index("ix_intake_documents_interpretation_status", "intake_documents", ["interpretation_status"])

    op.create_table(
        "agent_tasks",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("task_id", sa.String(length=128), nullable=False),
        sa.Column("business_id", sa.String(length=128), nullable=False),
        sa.Column("workflow_id", sa.String(length=128), nullable=False),
        sa.Column("originating_agent", sa.String(length=64), nullable=False),
        sa.Column("receiving_agent", sa.String(length=64), nullable=False),
        sa.Column("task_type", sa.String(length=64), nullable=False),
        sa.Column("related_record_ids_json", _JSONB, nullable=False),
        sa.Column("correlation_id", sa.String(length=128), nullable=False),
        sa.Column("package_version", sa.String(length=128), nullable=True),
        sa.Column("idempotency_key", sa.String(length=192), nullable=False),
        sa.Column("payload_json", _JSONB, nullable=False),
        sa.Column("result_json", _JSONB, nullable=True),
        sa.Column("status", sa.String(length=32), server_default="PENDING", nullable=False),
        sa.Column("attempt_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("max_attempts", sa.Integer(), server_default="3", nullable=False),
        sa.Column("next_run_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("locked_by", sa.String(length=128), nullable=True),
        sa.Column("locked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("heartbeat_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_agent_tasks_task_id", "agent_tasks", ["task_id"], unique=True)
    op.create_index("ix_agent_tasks_business_id", "agent_tasks", ["business_id"])
    op.create_index("ix_agent_tasks_workflow_id", "agent_tasks", ["workflow_id"])
    op.create_index("ix_agent_tasks_receiving_agent", "agent_tasks", ["receiving_agent"])
    op.create_index("ix_agent_tasks_task_type", "agent_tasks", ["task_type"])
    op.create_index("ix_agent_tasks_correlation_id", "agent_tasks", ["correlation_id"])
    op.create_index("ix_agent_tasks_idempotency_key", "agent_tasks", ["idempotency_key"])
    op.create_index("ix_agent_tasks_status", "agent_tasks", ["status"])
    op.create_index(
        "uq_active_agent_task",
        "agent_tasks",
        ["idempotency_key"],
        unique=True,
        postgresql_where=sa.text("status IN ('PENDING', 'CLAIMED', 'RUNNING', 'RETRY_WAIT')"),
        sqlite_where=sa.text("status IN ('PENDING', 'CLAIMED', 'RUNNING', 'RETRY_WAIT')"),
    )


def downgrade() -> None:
    """Revert Phase 1 schema extensions."""
    op.drop_table("agent_tasks")
    op.drop_index("ix_intake_documents_interpretation_status", table_name="intake_documents")
    op.drop_column("intake_documents", "interpretation_status")
    op.drop_column("intake_documents", "raw_understanding_json")
    op.drop_column("business_profile_facts", "affected_record_ids_json")
    op.drop_column("business_profile_facts", "correction_reason")
    op.drop_column("business_profile_facts", "corrected_by_subject_id")
    op.drop_column("case_assessment_versions", "profile_version_hash")
    op.drop_column("case_assessments", "profile_version_hash")
    op.drop_column("case_assessments", "stale_reason")
    op.drop_column("case_assessments", "is_stale")
