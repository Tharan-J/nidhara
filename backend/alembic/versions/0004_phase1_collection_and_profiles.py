"""phase1_collection_and_profiles

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-16 20:55:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0004"
down_revision: Union[str, None] = "0003"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. Extend businesses with owner & business profile fields
    op.add_column("businesses", sa.Column("owner_name", sa.Text(), nullable=True))
    op.add_column("businesses", sa.Column("owner_gender", sa.Text(), nullable=True))
    op.add_column(
        "businesses",
        sa.Column("preferred_language", sa.Text(), server_default="en", nullable=True),
    )
    op.add_column("businesses", sa.Column("phone", sa.Text(), nullable=True))
    op.add_column("businesses", sa.Column("udyam_number", sa.Text(), nullable=True))
    op.add_column("businesses", sa.Column("annual_turnover_inr", sa.Numeric(), nullable=True))
    op.add_column(
        "businesses",
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=True),
    )

    # 2. Collection sessions (checklist + deferred processing state)
    op.create_table(
        "collection_sessions",
        sa.Column("collection_id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("businesses.user_id"),
            nullable=False,
        ),
        sa.Column("status", sa.Text(), server_default="collecting", nullable=False),
        sa.Column("checklist_json", postgresql.JSONB(), server_default="{}", nullable=False),
        sa.Column("missing_fields_json", postgresql.JSONB(), server_default="[]", nullable=False),
        sa.Column("completion_pct", sa.Integer(), server_default="0", nullable=False),
        sa.Column("workflow_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("processing_error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_collection_sessions_user_id", "collection_sessions", ["user_id"])
    op.create_index("ix_collection_sessions_status", "collection_sessions", ["status"])
    op.create_index("ix_collection_sessions_workflow_id", "collection_sessions", ["workflow_id"])

    # 3. Uploaded documents (persisted classification, extraction & BTEG link)
    op.create_table(
        "uploaded_documents",
        sa.Column("document_id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("businesses.user_id"),
            nullable=False,
        ),
        sa.Column(
            "collection_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("collection_sessions.collection_id"),
            nullable=True,
        ),
        sa.Column("original_filename", sa.Text(), nullable=False),
        sa.Column("mime_type", sa.Text(), nullable=False),
        sa.Column("file_size_bytes", sa.Integer(), nullable=False),
        sa.Column("storage_path", sa.Text(), nullable=False),
        sa.Column("media_url", sa.Text(), nullable=False),
        sa.Column("document_category", sa.Text(), nullable=True),
        sa.Column("classification_confidence", sa.Text(), nullable=True),
        sa.Column("processing_status", sa.Text(), server_default="uploaded", nullable=False),
        sa.Column("extracted_data_json", postgresql.JSONB(), nullable=True),
        sa.Column("evidence_node_ids_json", postgresql.JSONB(), server_default="[]", nullable=False),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_uploaded_documents_user_id", "uploaded_documents", ["user_id"])
    op.create_index("ix_uploaded_documents_collection_id", "uploaded_documents", ["collection_id"])
    op.create_index("ix_uploaded_documents_document_category", "uploaded_documents", ["document_category"])
    op.create_index("ix_uploaded_documents_processing_status", "uploaded_documents", ["processing_status"])


def downgrade() -> None:
    op.drop_table("uploaded_documents")
    op.drop_table("collection_sessions")
    for col in (
        "updated_at",
        "annual_turnover_inr",
        "udyam_number",
        "phone",
        "preferred_language",
        "owner_gender",
        "owner_name",
    ):
        op.drop_column("businesses", col)
