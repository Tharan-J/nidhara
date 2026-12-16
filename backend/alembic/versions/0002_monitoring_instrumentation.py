"""monitoring_instrumentation

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-16 18:40:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0002"
down_revision: Union[str, None] = "0001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Extend llm_call_log
    op.add_column("llm_call_log", sa.Column("execution_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.add_column("llm_call_log", sa.Column("workflow_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.add_column("llm_call_log", sa.Column("provider", sa.Text(), nullable=True))
    op.add_column("llm_call_log", sa.Column("input_cost_usd", sa.Numeric(), nullable=True))
    op.add_column("llm_call_log", sa.Column("output_cost_usd", sa.Numeric(), nullable=True))
    op.add_column("llm_call_log", sa.Column("currency", sa.Text(), server_default="USD", nullable=False))
    op.add_column("llm_call_log", sa.Column("pricing_source", sa.Text(), nullable=True))
    op.add_column("llm_call_log", sa.Column("status", sa.Text(), server_default="SUCCESS", nullable=False))
    op.add_column("llm_call_log", sa.Column("error_category", sa.Text(), nullable=True))
    op.add_column("llm_call_log", sa.Column("retry_count", sa.Integer(), server_default="0", nullable=False))
    op.add_column("llm_call_log", sa.Column("timeout_ms", sa.Integer(), nullable=True))
    op.add_column("llm_call_log", sa.Column("request_timestamp", sa.DateTime(timezone=True), nullable=True))
    op.add_column("llm_call_log", sa.Column("response_timestamp", sa.DateTime(timezone=True), nullable=True))

    op.create_index("ix_llm_call_log_session_id", "llm_call_log", ["session_id"])
    op.create_index("ix_llm_call_log_execution_id", "llm_call_log", ["execution_id"])
    op.create_index("ix_llm_call_log_workflow_id", "llm_call_log", ["workflow_id"])
    op.create_index("ix_llm_call_log_agent_name", "llm_call_log", ["agent_name"])
    op.create_index("ix_llm_call_log_provider", "llm_call_log", ["provider"])
    op.create_index("ix_llm_call_log_model", "llm_call_log", ["model"])
    op.create_index("ix_llm_call_log_status", "llm_call_log", ["status"])
    op.create_index("ix_llm_call_log_timestamp", "llm_call_log", ["timestamp"])

    # Extend agent_trace
    op.add_column("agent_trace", sa.Column("workflow_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.add_column("agent_trace", sa.Column("business_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.add_column("agent_trace", sa.Column("parent_execution_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.add_column("agent_trace", sa.Column("task_type", sa.Text(), nullable=True))
    op.add_column("agent_trace", sa.Column("status", sa.Text(), server_default="COMPLETED", nullable=False))
    op.add_column("agent_trace", sa.Column("duration_ms", sa.Integer(), nullable=True))
    op.add_column("agent_trace", sa.Column("error_message", sa.Text(), nullable=True))

    op.create_index("ix_agent_trace_session_id", "agent_trace", ["session_id"])
    op.create_index("ix_agent_trace_workflow_id", "agent_trace", ["workflow_id"])
    op.create_index("ix_agent_trace_business_id", "agent_trace", ["business_id"])
    op.create_index("ix_agent_trace_agent_name", "agent_trace", ["agent_name"])
    op.create_index("ix_agent_trace_status", "agent_trace", ["status"])
    op.create_index("ix_agent_trace_node_entered_at", "agent_trace", ["node_entered_at"])

    # Create workflow_executions table
    op.create_table(
        "workflow_executions",
        sa.Column("workflow_id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("business_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("workflow_type", sa.Text(), server_default="msme_credit_readiness", nullable=False),
        sa.Column("status", sa.Text(), server_default="RUNNING", nullable=False),
        sa.Column("current_stage", sa.Text(), nullable=True),
        sa.Column("active_agent", sa.Text(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("duration_ms", sa.Integer(), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("revision", sa.Integer(), server_default="1", nullable=False),
    )
    op.create_index("ix_workflow_executions_business_id", "workflow_executions", ["business_id"])
    op.create_index("ix_workflow_executions_status", "workflow_executions", ["status"])
    op.create_index("ix_workflow_executions_started_at", "workflow_executions", ["started_at"])


def downgrade() -> None:
    op.drop_table("workflow_executions")
    op.drop_index("ix_agent_trace_node_entered_at", "agent_trace")
    op.drop_index("ix_agent_trace_status", "agent_trace")
    op.drop_index("ix_agent_trace_agent_name", "agent_trace")
    op.drop_index("ix_agent_trace_business_id", "agent_trace")
    op.drop_index("ix_agent_trace_workflow_id", "agent_trace")
    op.drop_index("ix_agent_trace_session_id", "agent_trace")
    for col in ["error_message", "duration_ms", "status", "task_type", "parent_execution_id", "business_id", "workflow_id"]:
        op.drop_column("agent_trace", col)

    op.drop_index("ix_llm_call_log_timestamp", "llm_call_log")
    op.drop_index("ix_llm_call_log_status", "llm_call_log")
    op.drop_index("ix_llm_call_log_model", "llm_call_log")
    op.drop_index("ix_llm_call_log_provider", "llm_call_log")
    op.drop_index("ix_llm_call_log_agent_name", "llm_call_log")
    op.drop_index("ix_llm_call_log_workflow_id", "llm_call_log")
    op.drop_index("ix_llm_call_log_execution_id", "llm_call_log")
    op.drop_index("ix_llm_call_log_session_id", "llm_call_log")
    for col in [
        "response_timestamp", "request_timestamp", "timeout_ms", "retry_count",
        "error_category", "status", "pricing_source", "currency",
        "output_cost_usd", "input_cost_usd", "provider", "workflow_id", "execution_id",
    ]:
        op.drop_column("llm_call_log", col)
