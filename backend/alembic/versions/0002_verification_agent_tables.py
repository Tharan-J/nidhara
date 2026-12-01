"""Verification Agent verification and structured audit tables.

Revision ID: 0002
Revises: 0001
Create Date: 2026-11-30
"""

from alembic import op
import sqlalchemy as sa

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "clarification_requests",
        sa.Column("requested_by_agent", sa.String(length=64), nullable=False, server_default="evidence_agent"),
    )
    op.add_column(
        "clarification_requests",
        sa.Column("graph_version", sa.String(length=64), nullable=True),
    )
    op.add_column(
        "clarification_requests",
        sa.Column("why_it_matters", sa.Text(), nullable=False, server_default=""),
    )
    op.add_column(
        "clarification_requests",
        sa.Column("priority", sa.String(length=32), nullable=False, server_default="MEDIUM"),
    )
    op.add_column(
        "clarification_requests",
        sa.Column("materiality", sa.String(length=32), nullable=False, server_default="MEDIUM"),
    )
    op.add_column(
        "clarification_requests",
        sa.Column("alternative_documents_csv", sa.Text(), nullable=False, server_default=""),
    )

    op.create_table(
        "verification_runs",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("verification_id", sa.String(length=128), nullable=False),
        sa.Column("workflow_id", sa.String(length=128), nullable=False),
        sa.Column("business_id", sa.String(length=128), nullable=False),
        sa.Column("graph_version", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=64), nullable=False),
        sa.Column("iterations", sa.Integer(), nullable=False),
        sa.Column("tool_calls_count", sa.Integer(), nullable=False),
        sa.Column("pending_clarification_id", sa.String(length=128), nullable=True),
        sa.Column("pending_evidence_message_id", sa.String(length=128), nullable=True),
        sa.Column("active_dossier_version", sa.String(length=64), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("verification_id"),
    )
    op.create_index("ix_verification_runs_verification_id", "verification_runs", ["verification_id"])
    op.create_index("ix_verification_runs_workflow_id", "verification_runs", ["workflow_id"])
    op.create_index("ix_verification_runs_business_id", "verification_runs", ["business_id"])

    op.create_table(
        "audit_events",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("event_id", sa.String(length=128), nullable=False),
        sa.Column("verification_id", sa.String(length=128), nullable=False),
        sa.Column("workflow_id", sa.String(length=128), nullable=False),
        sa.Column("business_id", sa.String(length=128), nullable=False),
        sa.Column("event_type", sa.String(length=64), nullable=False),
        sa.Column("actor_agent", sa.String(length=64), nullable=False),
        sa.Column("target_entity_type", sa.String(length=64), nullable=False),
        sa.Column("target_entity_id", sa.String(length=128), nullable=False),
        sa.Column("graph_version", sa.String(length=64), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["verification_id"], ["verification_runs.verification_id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("event_id"),
    )
    op.create_index("ix_audit_events_event_id", "audit_events", ["event_id"])
    op.create_index("ix_audit_events_verification_id", "audit_events", ["verification_id"])
    op.create_index("ix_audit_events_workflow_id", "audit_events", ["workflow_id"])
    op.create_index("ix_audit_events_business_id", "audit_events", ["business_id"])
    op.create_index("ix_audit_events_event_type", "audit_events", ["event_type"])

    op.create_table(
        "verification_tool_executions",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("execution_id", sa.String(length=128), nullable=False),
        sa.Column("verification_id", sa.String(length=128), nullable=False),
        sa.Column("workflow_id", sa.String(length=128), nullable=False),
        sa.Column("business_id", sa.String(length=128), nullable=False),
        sa.Column("calling_agent", sa.String(length=64), nullable=False),
        sa.Column("thread_id", sa.String(length=128), nullable=False),
        sa.Column("iteration", sa.Integer(), nullable=False),
        sa.Column("tool_name", sa.String(length=128), nullable=False),
        sa.Column("target_entity_id", sa.String(length=128), nullable=False),
        sa.Column("graph_version", sa.String(length=64), nullable=False),
        sa.Column("input_parameters_summary", sa.Text(), nullable=False),
        sa.Column("structured_result_summary", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("retry_count", sa.Integer(), nullable=False),
        sa.Column("duration_ms", sa.Integer(), nullable=False),
        sa.Column("executed_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["verification_id"], ["verification_runs.verification_id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("execution_id"),
    )
    op.create_index("ix_vte_execution_id", "verification_tool_executions", ["execution_id"])
    op.create_index("ix_vte_verification_id", "verification_tool_executions", ["verification_id"])
    op.create_index("ix_vte_workflow_id", "verification_tool_executions", ["workflow_id"])
    op.create_index("ix_vte_business_id", "verification_tool_executions", ["business_id"])
    op.create_index("ix_vte_thread_id", "verification_tool_executions", ["thread_id"])
    op.create_index("ix_vte_tool_name", "verification_tool_executions", ["tool_name"])

    op.create_table(
        "investigation_tasks",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("task_id", sa.String(length=128), nullable=False),
        sa.Column("verification_id", sa.String(length=128), nullable=False),
        sa.Column("workflow_id", sa.String(length=128), nullable=False),
        sa.Column("business_id", sa.String(length=128), nullable=False),
        sa.Column("thread_id", sa.String(length=128), nullable=False),
        sa.Column("thread_type", sa.String(length=64), nullable=False),
        sa.Column("target_entities_csv", sa.Text(), nullable=False),
        sa.Column("objective", sa.Text(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("priority", sa.String(length=32), nullable=False),
        sa.Column("dependency_task_ids_csv", sa.Text(), nullable=False),
        sa.Column("graph_version", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("outcome_summary", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["verification_id"], ["verification_runs.verification_id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("task_id"),
    )
    op.create_index("ix_investigation_tasks_task_id", "investigation_tasks", ["task_id"])
    op.create_index("ix_investigation_tasks_verification_id", "investigation_tasks", ["verification_id"])
    op.create_index("ix_investigation_tasks_workflow_id", "investigation_tasks", ["workflow_id"])
    op.create_index("ix_investigation_tasks_business_id", "investigation_tasks", ["business_id"])
    op.create_index("ix_investigation_tasks_thread_id", "investigation_tasks", ["thread_id"])

    op.create_table(
        "investigation_findings",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("finding_id", sa.String(length=128), nullable=False),
        sa.Column("verification_id", sa.String(length=128), nullable=False),
        sa.Column("task_id", sa.String(length=128), nullable=False),
        sa.Column("business_id", sa.String(length=128), nullable=False),
        sa.Column("thread_id", sa.String(length=128), nullable=False),
        sa.Column("claim_references_csv", sa.Text(), nullable=False),
        sa.Column("supporting_evidence_refs_csv", sa.Text(), nullable=False),
        sa.Column("evidence_strength", sa.String(length=64), nullable=False),
        sa.Column("validity_assessment", sa.String(length=64), nullable=False),
        sa.Column("consistency_assessment", sa.String(length=64), nullable=False),
        sa.Column("integrity_assessment", sa.String(length=64), nullable=False),
        sa.Column("finding_status", sa.String(length=32), nullable=False),
        sa.Column("reasoning_summary", sa.Text(), nullable=False),
        sa.Column("limitations", sa.Text(), nullable=False),
        sa.Column("graph_version", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["verification_id"], ["verification_runs.verification_id"]),
        sa.ForeignKeyConstraint(["task_id"], ["investigation_tasks.task_id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("finding_id"),
    )
    op.create_index("ix_investigation_findings_finding_id", "investigation_findings", ["finding_id"])
    op.create_index("ix_investigation_findings_verification_id", "investigation_findings", ["verification_id"])
    op.create_index("ix_investigation_findings_task_id", "investigation_findings", ["task_id"])
    op.create_index("ix_investigation_findings_business_id", "investigation_findings", ["business_id"])
    op.create_index("ix_investigation_findings_thread_id", "investigation_findings", ["thread_id"])

    op.create_table(
        "finding_history",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("history_id", sa.String(length=128), nullable=False),
        sa.Column("finding_id", sa.String(length=128), nullable=False),
        sa.Column("business_id", sa.String(length=128), nullable=False),
        sa.Column("previous_status", sa.String(length=32), nullable=False),
        sa.Column("new_status", sa.String(length=32), nullable=False),
        sa.Column("change_reason", sa.Text(), nullable=False),
        sa.Column("changed_by_agent", sa.String(length=64), nullable=False),
        sa.Column("graph_version", sa.String(length=64), nullable=False),
        sa.Column("changed_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["finding_id"], ["investigation_findings.finding_id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("history_id"),
    )
    op.create_index("ix_finding_history_history_id", "finding_history", ["history_id"])
    op.create_index("ix_finding_history_finding_id", "finding_history", ["finding_id"])
    op.create_index("ix_finding_history_business_id", "finding_history", ["business_id"])

    op.create_table(
        "agent_messages",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("message_id", sa.String(length=128), nullable=False),
        sa.Column("verification_id", sa.String(length=128), nullable=False),
        sa.Column("workflow_id", sa.String(length=128), nullable=False),
        sa.Column("business_id", sa.String(length=128), nullable=False),
        sa.Column("sender_agent", sa.String(length=64), nullable=False),
        sa.Column("recipient_agent", sa.String(length=64), nullable=False),
        sa.Column("message_type", sa.String(length=64), nullable=False),
        sa.Column("target_ids_csv", sa.Text(), nullable=False),
        sa.Column("question_text", sa.Text(), nullable=False),
        sa.Column("reason_text", sa.Text(), nullable=False),
        sa.Column("required_evidence_text", sa.Text(), nullable=False),
        sa.Column("response_text", sa.Text(), nullable=True),
        sa.Column("supporting_evidence_refs_csv", sa.Text(), nullable=False),
        sa.Column("assumptions_text", sa.Text(), nullable=False),
        sa.Column("limitations_text", sa.Text(), nullable=False),
        sa.Column("reassessment_outcome", sa.String(length=64), nullable=True),
        sa.Column("resulting_graph_version", sa.String(length=64), nullable=True),
        sa.Column("related_finding_ids_csv", sa.Text(), nullable=False),
        sa.Column("follow_up_action", sa.String(length=64), nullable=False),
        sa.Column("final_disposition", sa.String(length=64), nullable=False),
        sa.Column("graph_version", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("responded_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["verification_id"], ["verification_runs.verification_id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("message_id"),
    )
    op.create_index("ix_agent_messages_message_id", "agent_messages", ["message_id"])
    op.create_index("ix_agent_messages_verification_id", "agent_messages", ["verification_id"])
    op.create_index("ix_agent_messages_workflow_id", "agent_messages", ["workflow_id"])
    op.create_index("ix_agent_messages_business_id", "agent_messages", ["business_id"])

    op.create_table(
        "owner_responses",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("response_id", sa.String(length=128), nullable=False),
        sa.Column("clarification_id", sa.String(length=128), nullable=False),
        sa.Column("workflow_id", sa.String(length=128), nullable=False),
        sa.Column("business_id", sa.String(length=128), nullable=False),
        sa.Column("original_statement", sa.Text(), nullable=False),
        sa.Column("normalized_response", sa.Text(), nullable=False),
        sa.Column("responder_identity", sa.String(length=128), nullable=False),
        sa.Column("attachment_refs_csv", sa.Text(), nullable=False),
        sa.Column("related_claim_ids_csv", sa.Text(), nullable=False),
        sa.Column("disposition", sa.String(length=64), nullable=False),
        sa.Column("provenance_classification", sa.String(length=64), nullable=False),
        sa.Column("responded_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["clarification_id"], ["clarification_requests.clarification_id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("response_id"),
    )
    op.create_index("ix_owner_responses_response_id", "owner_responses", ["response_id"])
    op.create_index("ix_owner_responses_clarification_id", "owner_responses", ["clarification_id"])
    op.create_index("ix_owner_responses_workflow_id", "owner_responses", ["workflow_id"])
    op.create_index("ix_owner_responses_business_id", "owner_responses", ["business_id"])

    op.create_table(
        "owner_financial_interpretations",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("interpretation_id", sa.String(length=128), nullable=False),
        sa.Column("verification_id", sa.String(length=128), nullable=False),
        sa.Column("workflow_id", sa.String(length=128), nullable=False),
        sa.Column("business_id", sa.String(length=128), nullable=False),
        sa.Column("graph_version", sa.String(length=64), nullable=False),
        sa.Column("related_claim_ids_csv", sa.Text(), nullable=False),
        sa.Column("supporting_transaction_ids_csv", sa.Text(), nullable=False),
        sa.Column("supporting_document_ids_csv", sa.Text(), nullable=False),
        sa.Column("ai_interpretation_text", sa.Text(), nullable=False),
        sa.Column("is_ai_generated", sa.Boolean(), nullable=False),
        sa.Column("based_on_observed_records", sa.Boolean(), nullable=False),
        sa.Column("based_on_owner_statements", sa.Boolean(), nullable=False),
        sa.Column("owner_review_status", sa.String(length=32), nullable=False),
        sa.Column("owner_correction_text", sa.Text(), nullable=True),
        sa.Column("independent_corroboration_status", sa.String(length=64), nullable=False),
        sa.Column("disclosure_text", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["verification_id"], ["verification_runs.verification_id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("interpretation_id"),
    )
    op.create_index("ix_ofi_interpretation_id", "owner_financial_interpretations", ["interpretation_id"])
    op.create_index("ix_ofi_verification_id", "owner_financial_interpretations", ["verification_id"])
    op.create_index("ix_ofi_workflow_id", "owner_financial_interpretations", ["workflow_id"])
    op.create_index("ix_ofi_business_id", "owner_financial_interpretations", ["business_id"])

    op.create_table(
        "owner_approvals",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("approval_id", sa.String(length=128), nullable=False),
        sa.Column("interpretation_id", sa.String(length=128), nullable=False),
        sa.Column("business_id", sa.String(length=128), nullable=False),
        sa.Column("workflow_id", sa.String(length=128), nullable=False),
        sa.Column("owner_identity", sa.String(length=128), nullable=False),
        sa.Column("approval_status", sa.String(length=32), nullable=False),
        sa.Column("owner_notes", sa.Text(), nullable=False),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["interpretation_id"], ["owner_financial_interpretations.interpretation_id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("approval_id"),
    )
    op.create_index("ix_owner_approvals_approval_id", "owner_approvals", ["approval_id"])
    op.create_index("ix_owner_approvals_interpretation_id", "owner_approvals", ["interpretation_id"])
    op.create_index("ix_owner_approvals_business_id", "owner_approvals", ["business_id"])
    op.create_index("ix_owner_approvals_workflow_id", "owner_approvals", ["workflow_id"])

    op.create_table(
        "investigation_decisions",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("decision_id", sa.String(length=128), nullable=False),
        sa.Column("verification_id", sa.String(length=128), nullable=False),
        sa.Column("business_id", sa.String(length=128), nullable=False),
        sa.Column("task_id", sa.String(length=128), nullable=True),
        sa.Column("finding_id", sa.String(length=128), nullable=True),
        sa.Column("thread_id", sa.String(length=128), nullable=False),
        sa.Column("decision_type", sa.String(length=64), nullable=False),
        sa.Column("rationale", sa.Text(), nullable=False),
        sa.Column("evidence_refs_csv", sa.Text(), nullable=False),
        sa.Column("alternatives_considered", sa.Text(), nullable=False),
        sa.Column("resulting_action", sa.String(length=128), nullable=False),
        sa.Column("graph_version", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["verification_id"], ["verification_runs.verification_id"]),
        sa.ForeignKeyConstraint(["task_id"], ["investigation_tasks.task_id"]),
        sa.ForeignKeyConstraint(["finding_id"], ["investigation_findings.finding_id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("decision_id"),
    )
    op.create_index("ix_investigation_decisions_decision_id", "investigation_decisions", ["decision_id"])
    op.create_index("ix_investigation_decisions_verification_id", "investigation_decisions", ["verification_id"])
    op.create_index("ix_investigation_decisions_business_id", "investigation_decisions", ["business_id"])

    op.create_table(
        "cross_investigation_conflicts",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("conflict_id", sa.String(length=128), nullable=False),
        sa.Column("verification_id", sa.String(length=128), nullable=False),
        sa.Column("business_id", sa.String(length=128), nullable=False),
        sa.Column("conflict_type", sa.String(length=64), nullable=False),
        sa.Column("thread_a_id", sa.String(length=128), nullable=False),
        sa.Column("thread_b_id", sa.String(length=128), nullable=False),
        sa.Column("finding_a_id", sa.String(length=128), nullable=False),
        sa.Column("finding_b_id", sa.String(length=128), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("resolution_status", sa.String(length=32), nullable=False),
        sa.Column("resolution_summary", sa.Text(), nullable=False),
        sa.Column("graph_version", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["verification_id"], ["verification_runs.verification_id"]),
        sa.ForeignKeyConstraint(["finding_a_id"], ["investigation_findings.finding_id"]),
        sa.ForeignKeyConstraint(["finding_b_id"], ["investigation_findings.finding_id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("conflict_id"),
    )
    op.create_index("ix_cic_conflict_id", "cross_investigation_conflicts", ["conflict_id"])
    op.create_index("ix_cic_verification_id", "cross_investigation_conflicts", ["verification_id"])
    op.create_index("ix_cic_business_id", "cross_investigation_conflicts", ["business_id"])

    op.create_table(
        "conflict_resolution_history",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("history_id", sa.String(length=128), nullable=False),
        sa.Column("conflict_id", sa.String(length=128), nullable=False),
        sa.Column("business_id", sa.String(length=128), nullable=False),
        sa.Column("previous_status", sa.String(length=32), nullable=False),
        sa.Column("new_status", sa.String(length=32), nullable=False),
        sa.Column("resolution_notes", sa.Text(), nullable=False),
        sa.Column("resolved_by", sa.String(length=64), nullable=False),
        sa.Column("changed_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["conflict_id"], ["cross_investigation_conflicts.conflict_id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("history_id"),
    )
    op.create_index("ix_crh_history_id", "conflict_resolution_history", ["history_id"])
    op.create_index("ix_crh_conflict_id", "conflict_resolution_history", ["conflict_id"])
    op.create_index("ix_crh_business_id", "conflict_resolution_history", ["business_id"])

    op.create_table(
        "dossier_versions",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("dossier_id", sa.String(length=128), nullable=False),
        sa.Column("verification_id", sa.String(length=128), nullable=False),
        sa.Column("workflow_id", sa.String(length=128), nullable=False),
        sa.Column("business_id", sa.String(length=128), nullable=False),
        sa.Column("dossier_version", sa.String(length=64), nullable=False),
        sa.Column("graph_version", sa.String(length=64), nullable=False),
        sa.Column("section_1_business_financial_overview", sa.Text(), nullable=False),
        sa.Column("section_2_verified_evidence", sa.Text(), nullable=False),
        sa.Column("section_3_qualified_evidence", sa.Text(), nullable=False),
        sa.Column("section_4_business_context_interpretation", sa.Text(), nullable=False),
        sa.Column("section_5_discrepancies_and_integrity", sa.Text(), nullable=False),
        sa.Column("section_6_evidence_gaps_and_limitations", sa.Text(), nullable=False),
        sa.Column("section_7_recommendations", sa.Text(), nullable=False),
        sa.Column("section_8_audit_traceability", sa.Text(), nullable=False),
        sa.Column("disclosure_included", sa.Boolean(), nullable=False),
        sa.Column("generated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["verification_id"], ["verification_runs.verification_id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("dossier_id"),
        sa.UniqueConstraint("verification_id", "dossier_version", name="uq_verification_dossier_version"),
    )
    op.create_index("ix_dossier_versions_dossier_id", "dossier_versions", ["dossier_id"])
    op.create_index("ix_dossier_versions_verification_id", "dossier_versions", ["verification_id"])
    op.create_index("ix_dossier_versions_workflow_id", "dossier_versions", ["workflow_id"])
    op.create_index("ix_dossier_versions_business_id", "dossier_versions", ["business_id"])


def downgrade() -> None:
    op.drop_table("dossier_versions")
    op.drop_table("conflict_resolution_history")
    op.drop_table("cross_investigation_conflicts")
    op.drop_table("investigation_decisions")
    op.drop_table("owner_approvals")
    op.drop_table("owner_financial_interpretations")
    op.drop_table("owner_responses")
    op.drop_table("agent_messages")
    op.drop_table("finding_history")
    op.drop_table("investigation_findings")
    op.drop_table("investigation_tasks")
    op.drop_table("verification_tool_executions")
    op.drop_table("audit_events")
    op.drop_table("verification_runs")
    op.drop_column("clarification_requests", "alternative_documents_csv")
    op.drop_column("clarification_requests", "materiality")
    op.drop_column("clarification_requests", "priority")
    op.drop_column("clarification_requests", "why_it_matters")
    op.drop_column("clarification_requests", "graph_version")
    op.drop_column("clarification_requests", "requested_by_agent")
