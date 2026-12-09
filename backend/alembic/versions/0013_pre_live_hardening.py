"""Add Document AI job tracking, notification retries, and external AI usage table.

Revision ID: 0013
Revises: 0012
Create Date: 2026-12-07 00:30:00.000000
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "0013"
down_revision = "0012"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Add Document AI tracking, notification retry columns, and external_ai_usage_records."""
    op.add_column("intake_documents", sa.Column("sarvam_job_id", sa.String(length=128), nullable=True))
    op.add_column("intake_documents", sa.Column("sarvam_job_status", sa.String(length=32), nullable=True))
    op.add_column("intake_documents", sa.Column("sarvam_operation_type", sa.String(length=32), nullable=True))
    op.create_index("ix_intake_documents_sarvam_job_id", "intake_documents", ["sarvam_job_id"])

    op.add_column(
        "intake_notification_events",
        sa.Column("retry_count", sa.Integer(), server_default="0", nullable=False),
    )
    op.add_column(
        "intake_notification_events",
        sa.Column("max_retries", sa.Integer(), server_default="3", nullable=False),
    )
    op.add_column(
        "intake_notification_events",
        sa.Column("next_retry_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "intake_notification_events",
        sa.Column("last_error", sa.Text(), nullable=True),
    )

    op.create_table(
        "external_ai_usage_records",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("usage_id", sa.String(length=128), nullable=False),
        sa.Column("workflow_id", sa.String(length=128), nullable=False),
        sa.Column("business_id", sa.String(length=128), nullable=False),
        sa.Column("session_id", sa.String(length=128), nullable=True),
        sa.Column("agent_name", sa.String(length=64), server_default="intake_agent", nullable=False),
        sa.Column("provider", sa.String(length=64), server_default="sarvam", nullable=False),
        sa.Column("service_type", sa.String(length=32), nullable=False),
        sa.Column("model", sa.String(length=128), nullable=False),
        sa.Column("request_count", sa.Integer(), server_default="1", nullable=False),
        sa.Column("audio_duration_seconds", sa.Numeric(precision=12, scale=3), nullable=True),
        sa.Column("character_count", sa.Integer(), nullable=True),
        sa.Column("page_count", sa.Integer(), nullable=True),
        sa.Column("operation_type", sa.String(length=32), nullable=True),
        sa.Column("status", sa.String(length=32), server_default="SUCCESS", nullable=False),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_external_ai_usage_records_usage_id", "external_ai_usage_records", ["usage_id"], unique=True)
    op.create_index("ix_external_ai_usage_records_workflow_id", "external_ai_usage_records", ["workflow_id"])
    op.create_index("ix_external_ai_usage_records_business_id", "external_ai_usage_records", ["business_id"])
    op.create_index("ix_external_ai_usage_records_session_id", "external_ai_usage_records", ["session_id"])
    op.create_index("ix_external_ai_usage_records_agent_name", "external_ai_usage_records", ["agent_name"])
    op.create_index("ix_external_ai_usage_records_provider", "external_ai_usage_records", ["provider"])
    op.create_index("ix_external_ai_usage_records_service_type", "external_ai_usage_records", ["service_type"])
    op.create_index("ix_external_ai_usage_records_created_at", "external_ai_usage_records", ["created_at"])


def downgrade() -> None:
    """Drop external_ai_usage_records and 0013 columns."""
    op.drop_table("external_ai_usage_records")
    op.drop_column("intake_notification_events", "last_error")
    op.drop_column("intake_notification_events", "next_retry_at")
    op.drop_column("intake_notification_events", "max_retries")
    op.drop_column("intake_notification_events", "retry_count")
    op.drop_index("ix_intake_documents_sarvam_job_id", table_name="intake_documents")
    op.drop_column("intake_documents", "sarvam_operation_type")
    op.drop_column("intake_documents", "sarvam_job_status")
    op.drop_column("intake_documents", "sarvam_job_id")
