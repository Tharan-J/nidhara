"""renumber_evidence_tiers_t1_t2_t3

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-16 23:40:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "0007"
down_revision: Union[str, None] = "0006"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        sa.text(
            """
            UPDATE evidence_graph
            SET graph_json = replace(
                replace(graph_json::text, 'T3_owner_documentary', 'T2_owner_documentary'),
                'T4_self_declared',
                'T3_self_declared'
            )::jsonb
            WHERE graph_json::text LIKE '%T3_owner_documentary%'
               OR graph_json::text LIKE '%T4_self_declared%';
            """
        )
    )


def downgrade() -> None:
    op.execute(
        sa.text(
            """
            UPDATE evidence_graph
            SET graph_json = replace(
                replace(graph_json::text, 'T3_self_declared', 'T4_self_declared'),
                'T2_owner_documentary',
                'T3_owner_documentary'
            )::jsonb
            WHERE graph_json::text LIKE '%T3_self_declared%'
               OR graph_json::text LIKE '%T2_owner_documentary%';
            """
        )
    )
