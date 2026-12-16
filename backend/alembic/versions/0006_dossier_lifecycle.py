"""dossier_lifecycle

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-16 21:25:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0006"
down_revision: Union[str, None] = "0005"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("dossiers", sa.Column("business_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.add_column("dossiers", sa.Column("workflow_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.add_column("dossiers", sa.Column("explicit_requested_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("dossiers", sa.Column("generated_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column(
        "dossiers",
        sa.Column("generation_status", sa.Text(), server_default="completed", nullable=False),
    )
    op.add_column("dossiers", sa.Column("pdf_storage_path", sa.Text(), nullable=True))
    op.add_column("dossiers", sa.Column("pdf_file_size", sa.Integer(), nullable=True))
    op.add_column("dossiers", sa.Column("version", sa.Integer(), server_default="1", nullable=False))
    op.add_column("dossiers", sa.Column("data_snapshot_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("dossiers", sa.Column("input_hash", sa.Text(), nullable=True))
    op.add_column("dossiers", sa.Column("error_message", sa.Text(), nullable=True))

    op.create_index("ix_dossiers_user_id", "dossiers", ["user_id"])
    op.create_index("ix_dossiers_business_id", "dossiers", ["business_id"])
    op.create_index("ix_dossiers_workflow_id", "dossiers", ["workflow_id"])
    op.create_index("ix_dossiers_generation_status", "dossiers", ["generation_status"])
    op.create_index("ix_dossiers_input_hash", "dossiers", ["input_hash"])


def downgrade() -> None:
    op.drop_index("ix_dossiers_input_hash", "dossiers")
    op.drop_index("ix_dossiers_generation_status", "dossiers")
    op.drop_index("ix_dossiers_workflow_id", "dossiers")
    op.drop_index("ix_dossiers_business_id", "dossiers")
    op.drop_index("ix_dossiers_user_id", "dossiers")
    for col in (
        "error_message",
        "input_hash",
        "data_snapshot_at",
        "version",
        "pdf_file_size",
        "pdf_storage_path",
        "generation_status",
        "generated_at",
        "explicit_requested_at",
        "workflow_id",
        "business_id",
    ):
        op.drop_column("dossiers", col)
