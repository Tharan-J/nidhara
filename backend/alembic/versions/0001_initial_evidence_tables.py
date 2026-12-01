"""Initial Evidence Agent tables.

Revision ID: 0001
Revises:
Create Date: 2026-11-29
"""

from alembic import op
import sqlalchemy as sa

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "intake_packages",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("workflow_id", sa.String(length=128), nullable=False),
        sa.Column("package_id", sa.String(length=128), nullable=False),
        sa.Column("business_id", sa.String(length=128), nullable=False),
        sa.Column("payload_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("workflow_id"),
    )
    op.create_index("ix_intake_packages_workflow_id", "intake_packages", ["workflow_id"])
    op.create_index("ix_intake_packages_business_id", "intake_packages", ["business_id"])

    op.create_table(
        "evidence_runs",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("workflow_id", sa.String(length=128), nullable=False),
        sa.Column("business_id", sa.String(length=128), nullable=False),
        sa.Column("status", sa.String(length=64), nullable=False),
        sa.Column("current_graph_version", sa.String(length=64), nullable=True),
        sa.Column("iterations", sa.Integer(), nullable=False),
        sa.Column("tool_calls_count", sa.Integer(), nullable=False),
        sa.Column("pending_clarification_id", sa.String(length=128), nullable=True),
        sa.Column("messages_json", sa.JSON(), nullable=False),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("workflow_id"),
    )
    op.create_index("ix_evidence_runs_workflow_id", "evidence_runs", ["workflow_id"])
    op.create_index("ix_evidence_runs_business_id", "evidence_runs", ["business_id"])

    op.create_table(
        "tool_execution_traces",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("workflow_id", sa.String(length=128), nullable=False),
        sa.Column("business_id", sa.String(length=128), nullable=False),
        sa.Column("iteration", sa.Integer(), nullable=False),
        sa.Column("tool_name", sa.String(length=128), nullable=False),
        sa.Column("arguments_json", sa.JSON(), nullable=False),
        sa.Column("result_json", sa.JSON(), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("duration_ms", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_tool_execution_traces_workflow_id", "tool_execution_traces", ["workflow_id"])
    op.create_index("ix_tool_execution_traces_business_id", "tool_execution_traces", ["business_id"])

    op.create_table(
        "llm_usage_records",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("workflow_id", sa.String(length=128), nullable=False),
        sa.Column("business_id", sa.String(length=128), nullable=False),
        sa.Column("provider", sa.String(length=64), nullable=False),
        sa.Column("model", sa.String(length=128), nullable=False),
        sa.Column("prompt_tokens", sa.Integer(), nullable=False),
        sa.Column("completion_tokens", sa.Integer(), nullable=False),
        sa.Column("total_tokens", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_llm_usage_records_workflow_id", "llm_usage_records", ["workflow_id"])
    op.create_index("ix_llm_usage_records_business_id", "llm_usage_records", ["business_id"])

    op.create_table(
        "clarification_requests",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("clarification_id", sa.String(length=128), nullable=False),
        sa.Column("workflow_id", sa.String(length=128), nullable=False),
        sa.Column("business_id", sa.String(length=128), nullable=False),
        sa.Column("affected_record_ids_json", sa.JSON(), nullable=False),
        sa.Column("ambiguity_description", sa.Text(), nullable=False),
        sa.Column("possible_interpretations_json", sa.JSON(), nullable=False),
        sa.Column("question_for_business_owner", sa.Text(), nullable=False),
        sa.Column("required_context", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("owner_response", sa.Text(), nullable=True),
        sa.Column("responded_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("provenance_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("clarification_id"),
    )
    op.create_index("ix_clarification_requests_clarification_id", "clarification_requests", ["clarification_id"])
    op.create_index("ix_clarification_requests_workflow_id", "clarification_requests", ["workflow_id"])
    op.create_index("ix_clarification_requests_business_id", "clarification_requests", ["business_id"])

    op.create_table(
        "verification_packages",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("workflow_id", sa.String(length=128), nullable=False),
        sa.Column("business_id", sa.String(length=128), nullable=False),
        sa.Column("graph_version", sa.String(length=64), nullable=False),
        sa.Column("package_json", sa.JSON(), nullable=False),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_verification_packages_workflow_id", "verification_packages", ["workflow_id"])
    op.create_index("ix_verification_packages_business_id", "verification_packages", ["business_id"])

    op.create_table(
        "graph_versions",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("business_id", sa.String(length=128), nullable=False),
        sa.Column("graph_version", sa.String(length=64), nullable=False),
        sa.Column("parent_graph_version", sa.String(length=64), nullable=True),
        sa.Column("version_reason", sa.Text(), nullable=False),
        sa.Column("submitted_for_verification", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("business_id", "graph_version", name="uq_business_graph_version"),
    )
    op.create_index("ix_graph_versions_business_id", "graph_versions", ["business_id"])

    op.create_table(
        "transaction_allocations",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("business_id", sa.String(length=128), nullable=False),
        sa.Column("graph_version", sa.String(length=64), nullable=False),
        sa.Column("transaction_id", sa.String(length=128), nullable=False),
        sa.Column("invoice_id", sa.String(length=128), nullable=False),
        sa.Column("allocated_amount", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_transaction_allocations_business_id", "transaction_allocations", ["business_id"])
    op.create_index("ix_transaction_allocations_transaction_id", "transaction_allocations", ["transaction_id"])
    op.create_index("ix_transaction_allocations_invoice_id", "transaction_allocations", ["invoice_id"])


def downgrade() -> None:
    op.drop_table("transaction_allocations")
    op.drop_table("graph_versions")
    op.drop_table("verification_packages")
    op.drop_table("clarification_requests")
    op.drop_table("llm_usage_records")
    op.drop_table("tool_execution_traces")
    op.drop_table("evidence_runs")
    op.drop_table("intake_packages")
