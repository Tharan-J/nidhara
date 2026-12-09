"""Add Intake Agent tables and ClarificationRequestRecord intake tracking columns.

Revision ID: 0012
Revises: 0011
Create Date: 2026-12-07 00:00:00.000000
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0012"
down_revision = "0011"
branch_labels = None
depends_on = None

_JSONB = postgresql.JSONB(astext_type=sa.Text()).with_variant(sa.JSON(), "sqlite")


def upgrade() -> None:
    """Create Intake Agent tables and add intake tracking columns to clarification_requests."""
    op.add_column("clarification_requests", sa.Column("execution_id", sa.String(length=128), nullable=True))
    op.add_column(
        "clarification_requests",
        sa.Column("expected_response_type", sa.String(length=64), server_default="TEXT_OR_VOICE", nullable=False),
    )
    op.add_column("clarification_requests", sa.Column("required_evidence_type", sa.String(length=128), nullable=True))
    op.add_column("clarification_requests", sa.Column("intake_session_id", sa.String(length=128), nullable=True))
    op.add_column("clarification_requests", sa.Column("presented_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("clarification_requests", sa.Column("routed_back_at", sa.DateTime(timezone=True), nullable=True))
    op.create_index("ix_clarification_requests_intake_session_id", "clarification_requests", ["intake_session_id"])

    op.create_table(
        "intake_sessions",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("session_id", sa.String(length=128), nullable=False),
        sa.Column("workflow_id", sa.String(length=128), nullable=False),
        sa.Column("business_id", sa.String(length=128), nullable=False),
        sa.Column("owner_subject_id", sa.String(length=128), server_default="local-dev", nullable=False),
        sa.Column("preferred_language", sa.String(length=16), server_default="ta-IN", nullable=False),
        sa.Column("status", sa.String(length=32), server_default="ACTIVE", nullable=False),
        sa.Column("current_domain", sa.String(length=64), server_default="owner_identity", nullable=False),
        sa.Column("iterations", sa.Integer(), server_default="0", nullable=False),
        sa.Column("tool_calls_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("messages_json", _JSONB, nullable=False),
        sa.Column("completeness_json", _JSONB, nullable=False),
        sa.Column("submitted_package_id", sa.String(length=128), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_intake_sessions_session_id", "intake_sessions", ["session_id"], unique=True)
    op.create_index("ix_intake_sessions_workflow_id", "intake_sessions", ["workflow_id"], unique=True)
    op.create_index("ix_intake_sessions_business_id", "intake_sessions", ["business_id"])
    op.create_index("ix_intake_sessions_status", "intake_sessions", ["status"])

    op.create_table(
        "intake_conversation_turns",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("turn_id", sa.String(length=128), nullable=False),
        sa.Column("session_id", sa.String(length=128), nullable=False),
        sa.Column("business_id", sa.String(length=128), nullable=False),
        sa.Column("turn_index", sa.Integer(), nullable=False),
        sa.Column("speaker", sa.String(length=32), nullable=False),
        sa.Column("input_modality", sa.String(length=16), nullable=False),
        sa.Column("original_text", sa.Text(), nullable=False),
        sa.Column("transcript_text", sa.Text(), nullable=True),
        sa.Column("language_code", sa.String(length=16), server_default="ta-IN", nullable=False),
        sa.Column("audio_storage_ref", sa.Text(), nullable=True),
        sa.Column("tts_audio_ref", sa.Text(), nullable=True),
        sa.Column("metadata_json", _JSONB, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["session_id"], ["intake_sessions.session_id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_intake_conversation_turns_turn_id", "intake_conversation_turns", ["turn_id"], unique=True)
    op.create_index("ix_intake_conversation_turns_session_id", "intake_conversation_turns", ["session_id"])
    op.create_index("ix_intake_conversation_turns_business_id", "intake_conversation_turns", ["business_id"])

    op.create_table(
        "business_profile_facts",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("fact_id", sa.String(length=128), nullable=False),
        sa.Column("session_id", sa.String(length=128), nullable=False),
        sa.Column("business_id", sa.String(length=128), nullable=False),
        sa.Column("domain", sa.String(length=64), nullable=False),
        sa.Column("field_path", sa.String(length=128), nullable=False),
        sa.Column("value_json", _JSONB, nullable=True),
        sa.Column("availability_status", sa.String(length=32), server_default="KNOWN", nullable=False),
        sa.Column("source_type", sa.String(length=64), server_default="OWNER_DECLARED", nullable=False),
        sa.Column("source_ref_id", sa.String(length=128), nullable=False),
        sa.Column("extraction_method", sa.String(length=64), server_default="CONVERSATION_LLM", nullable=False),
        sa.Column("extraction_confidence", sa.Numeric(precision=5, scale=4), nullable=True),
        sa.Column("owner_confirmation_status", sa.String(length=32), server_default="UNCONFIRMED", nullable=False),
        sa.Column("independent_verification_status", sa.String(length=32), server_default="UNVERIFIED", nullable=False),
        sa.Column("is_current", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("supersedes_fact_id", sa.String(length=128), nullable=True),
        sa.Column("conflict_note", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["session_id"], ["intake_sessions.session_id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_business_profile_facts_fact_id", "business_profile_facts", ["fact_id"], unique=True)
    op.create_index("ix_business_profile_facts_session_id", "business_profile_facts", ["session_id"])
    op.create_index("ix_business_profile_facts_business_id", "business_profile_facts", ["business_id"])
    op.create_index("ix_business_profile_facts_domain", "business_profile_facts", ["domain"])
    op.create_index("ix_business_profile_facts_field_path", "business_profile_facts", ["field_path"])
    op.create_index("ix_business_profile_facts_is_current", "business_profile_facts", ["is_current"])

    op.create_table(
        "intake_documents",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("document_id", sa.String(length=128), nullable=False),
        sa.Column("session_id", sa.String(length=128), nullable=False),
        sa.Column("business_id", sa.String(length=128), nullable=False),
        sa.Column("document_category", sa.String(length=64), server_default="OTHER", nullable=False),
        sa.Column("upload_source", sa.String(length=32), server_default="INDEPENDENT_LIBRARY", nullable=False),
        sa.Column("guidance_request_id", sa.String(length=128), nullable=True),
        sa.Column("original_filename", sa.String(length=256), nullable=False),
        sa.Column("mime_type", sa.String(length=128), nullable=False),
        sa.Column("file_size_bytes", sa.Integer(), nullable=False),
        sa.Column("sha256_hash", sa.String(length=64), nullable=False),
        sa.Column("storage_uri", sa.Text(), nullable=False),
        sa.Column("ocr_status", sa.String(length=32), server_default="PENDING", nullable=False),
        sa.Column("extraction_model", sa.String(length=128), nullable=True),
        sa.Column("extraction_version", sa.String(length=32), nullable=True),
        sa.Column("raw_ocr_text", sa.Text(), nullable=True),
        sa.Column("extracted_fields_json", _JSONB, nullable=False),
        sa.Column("field_confidences_json", _JSONB, nullable=False),
        sa.Column("pages_json", _JSONB, nullable=False),
        sa.Column("extraction_error", sa.Text(), nullable=True),
        sa.Column("extracted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["session_id"], ["intake_sessions.session_id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_intake_documents_document_id", "intake_documents", ["document_id"], unique=True)
    op.create_index("ix_intake_documents_session_id", "intake_documents", ["session_id"])
    op.create_index("ix_intake_documents_business_id", "intake_documents", ["business_id"])
    op.create_index("ix_intake_documents_sha256_hash", "intake_documents", ["sha256_hash"])
    op.create_index("ix_intake_documents_ocr_status", "intake_documents", ["ocr_status"])

    op.create_table(
        "intake_document_jobs",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("job_id", sa.String(length=128), nullable=False),
        sa.Column("document_id", sa.String(length=128), nullable=False),
        sa.Column("session_id", sa.String(length=128), nullable=False),
        sa.Column("business_id", sa.String(length=128), nullable=False),
        sa.Column("status", sa.String(length=32), server_default="PENDING", nullable=False),
        sa.Column("attempt_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("max_attempts", sa.Integer(), server_default="3", nullable=False),
        sa.Column("next_run_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("locked_by", sa.String(length=128), nullable=True),
        sa.Column("locked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("heartbeat_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["document_id"], ["intake_documents.document_id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_intake_document_jobs_job_id", "intake_document_jobs", ["job_id"], unique=True)
    op.create_index("ix_intake_document_jobs_document_id", "intake_document_jobs", ["document_id"])
    op.create_index("ix_intake_document_jobs_session_id", "intake_document_jobs", ["session_id"])
    op.create_index("ix_intake_document_jobs_business_id", "intake_document_jobs", ["business_id"])
    op.create_index("ix_intake_document_jobs_status", "intake_document_jobs", ["status"])
    op.create_index(
        "uq_active_intake_doc_job",
        "intake_document_jobs",
        ["document_id"],
        unique=True,
        postgresql_where=sa.text("status IN ('PENDING', 'CLAIMED', 'RUNNING', 'RETRY_WAIT')"),
        sqlite_where=sa.text("status IN ('PENDING', 'CLAIMED', 'RUNNING', 'RETRY_WAIT')"),
    )

    op.create_table(
        "intake_notification_preferences",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("business_id", sa.String(length=128), nullable=False),
        sa.Column("opted_in", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("preferred_channel", sa.String(length=32), server_default="IN_APP_VOICE", nullable=False),
        sa.Column("preferred_language", sa.String(length=16), server_default="ta-IN", nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_intake_notification_preferences_business_id",
        "intake_notification_preferences",
        ["business_id"],
        unique=True,
    )

    op.create_table(
        "intake_notification_events",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("event_id", sa.String(length=128), nullable=False),
        sa.Column("business_id", sa.String(length=128), nullable=False),
        sa.Column("workflow_id", sa.String(length=128), nullable=False),
        sa.Column("case_id", sa.String(length=128), nullable=True),
        sa.Column("dossier_id", sa.String(length=128), nullable=True),
        sa.Column("event_type", sa.String(length=64), nullable=False),
        sa.Column("eligible", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("delivered", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("message_text", sa.Text(), nullable=False),
        sa.Column("metadata_json", _JSONB, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_intake_notification_events_event_id", "intake_notification_events", ["event_id"], unique=True)
    op.create_index("ix_intake_notification_events_business_id", "intake_notification_events", ["business_id"])
    op.create_index("ix_intake_notification_events_workflow_id", "intake_notification_events", ["workflow_id"])
    op.create_index("ix_intake_notification_events_case_id", "intake_notification_events", ["case_id"])
    op.create_index("ix_intake_notification_events_event_type", "intake_notification_events", ["event_type"])


def downgrade() -> None:
    """Drop Intake Agent tables and clarification_requests intake tracking columns."""
    op.drop_table("intake_notification_events")
    op.drop_table("intake_notification_preferences")
    op.drop_table("intake_document_jobs")
    op.drop_table("intake_documents")
    op.drop_table("business_profile_facts")
    op.drop_table("intake_conversation_turns")
    op.drop_table("intake_sessions")

    op.drop_index("ix_clarification_requests_intake_session_id", table_name="clarification_requests")
    op.drop_column("clarification_requests", "routed_back_at")
    op.drop_column("clarification_requests", "presented_at")
    op.drop_column("clarification_requests", "intake_session_id")
    op.drop_column("clarification_requests", "required_evidence_type")
    op.drop_column("clarification_requests", "expected_response_type")
    op.drop_column("clarification_requests", "execution_id")
