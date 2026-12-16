"""phase2_tier_migration_and_workflow_state

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-16 21:05:00.000000

"""
from typing import Sequence, Union
import json
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0005"
down_revision: Union[str, None] = "0004"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _remap_graph_tiers(conn, tier_map: dict[str, str]) -> None:
    rows = conn.execute(sa.text("SELECT user_id, graph_json FROM evidence_graph")).fetchall()
    for user_id, graph_json in rows:
        if not graph_json or not isinstance(graph_json, dict):
            continue
        nodes = graph_json.get("nodes")
        if not isinstance(nodes, list):
            continue
        changed = False
        for node in nodes:
            old_tier = node.get("tier")
            if old_tier in tier_map:
                node["tier"] = tier_map[old_tier]
                changed = True
        if changed:
            conn.execute(
                sa.text("UPDATE evidence_graph SET graph_json = CAST(:gj AS jsonb) WHERE user_id = :uid"),
                {"gj": json.dumps(graph_json), "uid": user_id},
            )


def upgrade() -> None:
    op.add_column(
        "workflow_executions",
        sa.Column("completed_nodes_json", postgresql.JSONB(), server_default="[]", nullable=False),
    )
    op.add_column(
        "workflow_executions",
        sa.Column("pending_clarification_json", postgresql.JSONB(), nullable=True),
    )
    op.add_column(
        "workflow_executions",
        sa.Column("retry_count", sa.Integer(), server_default="0", nullable=False),
    )

    # Preserve historical provenance without upgrading self-declared evidence:
    # legacy T3_self_declared -> T4_self_declared
    # legacy T2_owner_documentary -> T3_owner_documentary
    conn = op.get_bind()
    _remap_graph_tiers(
        conn,
        {
            "T3_self_declared": "T4_self_declared",
            "T2_owner_documentary": "T3_owner_documentary",
        },
    )


def downgrade() -> None:
    conn = op.get_bind()
    _remap_graph_tiers(
        conn,
        {
            "T3_owner_documentary": "T2_owner_documentary",
            "T4_self_declared": "T3_self_declared",
        },
    )

    op.drop_column("workflow_executions", "retry_count")
    op.drop_column("workflow_executions", "pending_clarification_json")
    op.drop_column("workflow_executions", "completed_nodes_json")
