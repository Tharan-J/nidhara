"""initial_schema

Revision ID: 0001
Revises: 
Create Date: 2026-12-16 14:00:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0001"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "businesses",
        sa.Column("user_id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("name", sa.Text(), nullable=True),
        sa.Column("address", sa.Text(), nullable=True),
        sa.Column("category", sa.Text(), nullable=True),
        sa.Column("constitution", sa.Text(), nullable=True),
        sa.Column("date_of_establishment", sa.Date(), nullable=True),
        sa.Column("pan_number", sa.Text(), nullable=True),
        sa.Column("sector", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )

    op.create_table(
        "evidence_graph",
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("businesses.user_id"), primary_key=True),
        sa.Column("graph_json", postgresql.JSONB(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )

    op.create_table(
        "clarifications",
        sa.Column("exchange_id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("session_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("businesses.user_id"), nullable=True),
        sa.Column("raised_by", sa.Text(), nullable=True),
        sa.Column("question", sa.Text(), nullable=True),
        sa.Column("related_node_id", sa.Text(), nullable=True),
        sa.Column("owner_response", sa.Text(), nullable=True),
        sa.Column("resolution", sa.Text(), nullable=True),
        sa.Column("timestamp_asked", sa.DateTime(timezone=True), nullable=True),
        sa.Column("timestamp_answered", sa.DateTime(timezone=True), nullable=True),
    )

    op.create_table(
        "receivables",
        sa.Column("receivable_id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("businesses.user_id"), nullable=True),
        sa.Column("node_id", sa.Text(), nullable=True),
        sa.Column("amount", sa.Numeric(), nullable=True),
        sa.Column("counterparty", sa.Text(), nullable=True),
        sa.Column("direction_class", sa.Text(), nullable=True),
        sa.Column("due_date", sa.Date(), nullable=True),
        sa.Column("flagged_overdue_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("status", sa.Text(), nullable=True),
        sa.Column("samadhaan_prefill_json", postgresql.JSONB(), nullable=True),
    )

    op.create_table(
        "schemes",
        sa.Column("scheme_code", sa.Text(), primary_key=True),
        sa.Column("scheme_name", sa.Text(), nullable=True),
        sa.Column("government_level", sa.Text(), nullable=True),
        sa.Column("implementing_agency", sa.Text(), nullable=True),
        sa.Column("scheme_type", sa.Text(), nullable=True),
        sa.Column("geography", sa.Text(), nullable=True),
        sa.Column("eligible_sectors", sa.Text(), nullable=True),
        sa.Column("business_stage", sa.Text(), nullable=True),
        sa.Column("beneficiary_type", sa.Text(), nullable=True),
        sa.Column("project_cost_min_inr", sa.Numeric(), nullable=True),
        sa.Column("project_cost_max_inr", sa.Numeric(), nullable=True),
        sa.Column("credit_facility_max_inr", sa.Numeric(), nullable=True),
        sa.Column("subsidy_rate_pct", sa.Numeric(), nullable=True),
        sa.Column("subsidy_cap_inr", sa.Numeric(), nullable=True),
        sa.Column("interest_subvention_pct", sa.Numeric(), nullable=True),
        sa.Column("collateral_rule", sa.Text(), nullable=True),
        sa.Column("who_applies", sa.Text(), nullable=True),
        sa.Column("eligibility_rules_json", postgresql.JSONB(), nullable=False),
        sa.Column("official_source_url", sa.Text(), nullable=True),
        sa.Column("review_required", sa.Text(), nullable=True),
        sa.Column("catalogue_version", sa.Text(), nullable=True),
    )

    op.create_table(
        "dossiers",
        sa.Column("dossier_id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("businesses.user_id"), nullable=True),
        sa.Column("session_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("scheme_code", sa.Text(), sa.ForeignKey("schemes.scheme_code"), nullable=True),
        sa.Column("dossier_json", postgresql.JSONB(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )

    op.create_table(
        "llm_call_log",
        sa.Column("call_id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("session_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("agent_name", sa.Text(), nullable=True),
        sa.Column("model", sa.Text(), nullable=True),
        sa.Column("prompt_tokens", sa.Integer(), nullable=True),
        sa.Column("completion_tokens", sa.Integer(), nullable=True),
        sa.Column("total_tokens", sa.Integer(), nullable=True),
        sa.Column("cost_usd", sa.Numeric(), nullable=True),
        sa.Column("latency_ms", sa.Integer(), nullable=True),
        sa.Column("timestamp", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )

    op.create_table(
        "agent_trace",
        sa.Column("event_id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("session_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("agent_name", sa.Text(), nullable=True),
        sa.Column("node_entered_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("node_exited_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("input_summary", sa.Text(), nullable=True),
        sa.Column("output_summary", sa.Text(), nullable=True),
        sa.Column("decision_taken", sa.Text(), nullable=True),
        sa.Column("next_node", sa.Text(), nullable=True),
    )

    op.create_table(
        "counterparty_aliases",
        sa.Column("alias_id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("businesses.user_id"), nullable=False),
        sa.Column("raw_name", sa.Text(), nullable=False),
        sa.Column("canonical_name", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )


def downgrade() -> None:
    op.drop_table("counterparty_aliases")
    op.drop_table("agent_trace")
    op.drop_table("llm_call_log")
    op.drop_table("dossiers")
    op.drop_table("schemes")
    op.drop_table("receivables")
    op.drop_table("clarifications")
    op.drop_table("evidence_graph")
    op.drop_table("businesses")
