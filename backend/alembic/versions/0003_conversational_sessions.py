"""conversational_sessions

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-16 19:45:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0003"
down_revision: Union[str, None] = "0002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "conversation_sessions",
        sa.Column("conversation_id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("businesses.user_id"),
            nullable=False,
        ),
        sa.Column("status", sa.Text(), server_default="active", nullable=False),
        sa.Column("current_intent", sa.Text(), nullable=True),
        sa.Column("collected_context_json", postgresql.JSONB(), server_default="{}", nullable=False),
        sa.Column("missing_fields_json", postgresql.JSONB(), server_default="[]", nullable=False),
        sa.Column("pending_questions_json", postgresql.JSONB(), server_default="[]", nullable=False),
        sa.Column("evidence_candidates_json", postgresql.JSONB(), server_default="[]", nullable=False),
        sa.Column("agent_findings_json", postgresql.JSONB(), server_default="{}", nullable=False),
        sa.Column("clarification_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("active_workflow_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("version", sa.Integer(), server_default="1", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_conversation_sessions_user_id", "conversation_sessions", ["user_id"])
    op.create_index("ix_conversation_sessions_status", "conversation_sessions", ["status"])

    op.create_table(
        "conversation_turns",
        sa.Column("turn_id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "conversation_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("conversation_sessions.conversation_id"),
            nullable=False,
        ),
        sa.Column("turn_index", sa.Integer(), nullable=False),
        sa.Column("idempotency_key", sa.Text(), nullable=True),
        sa.Column("role", sa.Text(), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("language_code", sa.Text(), server_default="en", nullable=False),
        sa.Column("intent", sa.Text(), nullable=True),
        sa.Column("workflow_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("response_payload_json", postgresql.JSONB(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_conversation_turns_conversation_id", "conversation_turns", ["conversation_id"])
    op.create_index("ix_conversation_turns_workflow_id", "conversation_turns", ["workflow_id"])
    op.create_index("ix_conversation_turns_created_at", "conversation_turns", ["created_at"])
    op.execute(
        "CREATE UNIQUE INDEX uq_conversation_turns_idempotency "
        "ON conversation_turns (conversation_id, idempotency_key) "
        "WHERE idempotency_key IS NOT NULL"
    )

    # Correlation columns on agent_trace, llm_call_log, workflow_executions
    for tbl in ("agent_trace", "llm_call_log", "workflow_executions"):
        op.add_column(tbl, sa.Column("conversation_id", postgresql.UUID(as_uuid=True), nullable=True))
        op.add_column(tbl, sa.Column("turn_id", postgresql.UUID(as_uuid=True), nullable=True))
        op.create_index(f"ix_{tbl}_conversation_id", tbl, ["conversation_id"])
        op.create_index(f"ix_{tbl}_turn_id", tbl, ["turn_id"])


def downgrade() -> None:
    for tbl in ("workflow_executions", "llm_call_log", "agent_trace"):
        op.drop_index(f"ix_{tbl}_turn_id", tbl)
        op.drop_index(f"ix_{tbl}_conversation_id", tbl)
        op.drop_column(tbl, "turn_id")
        op.drop_column(tbl, "conversation_id")

    op.execute("DROP INDEX IF EXISTS uq_conversation_turns_idempotency")
    op.drop_table("conversation_turns")
    op.drop_table("conversation_sessions")
