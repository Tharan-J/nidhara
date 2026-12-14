"""Create global_workflows table for GlobalStateManager."""

from alembic import op
import sqlalchemy as sa

revision = "0016"
down_revision = "0015"
branch_labels = None
depends_on = None


def upgrade() -> None:
    if "global_workflows" in sa.inspect(op.get_bind()).get_table_names():
        return
    op.create_table(
        "global_workflows",
        sa.Column("global_workflow_id", sa.String(64), primary_key=True),
        sa.Column("request_id", sa.String(128), nullable=False),
        sa.Column("business_id", sa.String(128), nullable=True),
        sa.Column("initiating_actor", sa.String(128), nullable=False),
        sa.Column("workflow_type", sa.String(64), nullable=False),
        sa.Column("current_stage", sa.String(64), nullable=False, server_default="INIT"),
        sa.Column("status", sa.String(32), nullable=False, server_default="CREATED"),
        sa.Column("active_agent", sa.String(64), nullable=True),
        sa.Column("evidence_workflow_id", sa.String(64), nullable=True),
        sa.Column("verification_id", sa.String(64), nullable=True),
        sa.Column("case_workflow_id", sa.String(64), nullable=True),
        sa.Column("evidence_graph_version", sa.String(64), nullable=True),
        sa.Column("verification_package_id", sa.String(64), nullable=True),
        sa.Column("dossier_id", sa.String(64), nullable=True),
        sa.Column("case_assessment_id", sa.String(64), nullable=True),
        sa.Column("pending_clarification_ids_json", sa.JSON(), nullable=False),
        sa.Column("admin_review_id", sa.String(64), nullable=True),
        sa.Column("pause_reason", sa.String(256), nullable=True),
        sa.Column("resume_token", sa.String(128), nullable=True),
        sa.Column("token_budget_limit", sa.Integer(), nullable=False, server_default="100000"),
        sa.Column("tokens_used", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("execution_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("revision", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("idempotency_key", sa.String(128), nullable=True, unique=True),
        sa.Column("failure_info_json", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_global_workflows_business_id", "global_workflows", ["business_id"])
    op.create_index("ix_global_workflows_workflow_type", "global_workflows", ["workflow_type"])
    op.create_index("ix_global_workflows_status", "global_workflows", ["status"])


def downgrade() -> None:
    op.drop_index("ix_global_workflows_status", table_name="global_workflows")
    op.drop_index("ix_global_workflows_workflow_type", table_name="global_workflows")
    op.drop_index("ix_global_workflows_business_id", table_name="global_workflows")
    op.drop_table("global_workflows")
