"""Add Case Agent appraisal, scheme, dossier, and durable job tables.

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-05 00:00:00.000000
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB


revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def _jsonb() -> sa.JSON:
    return JSONB().with_variant(sa.JSON(), "sqlite")


def upgrade() -> None:
    """Create Case Agent tables, allocation constraints, and immutability triggers."""
    op.create_unique_constraint(
        "uq_tx_inv_allocation",
        "transaction_allocations",
        ["business_id", "graph_version", "transaction_id", "invoice_id"],
    )
    op.create_check_constraint(
        "ck_allocation_positive",
        "transaction_allocations",
        "allocated_amount > 0",
    )

    op.create_table(
        "case_assessments",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("case_id", sa.String(length=128), nullable=False),
        sa.Column("business_id", sa.String(length=128), nullable=False),
        sa.Column("workflow_id", sa.String(length=128), nullable=False),
        sa.Column("latest_version_id", sa.String(length=128), nullable=True),
        sa.Column("loan_purpose", sa.Text(), nullable=False, server_default=""),
        sa.Column("requested_amount", sa.Numeric(18, 2), nullable=False),
        sa.Column("requested_tenure_months", sa.Integer(), nullable=False),
        sa.Column("proposed_interest_rate_pct", sa.Numeric(6, 4), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="PENDING"),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("case_id"),
    )
    op.create_index("ix_case_assessments_case_id", "case_assessments", ["case_id"])
    op.create_index("ix_case_assessments_business_id", "case_assessments", ["business_id"])
    op.create_index("ix_case_assessments_workflow_id", "case_assessments", ["workflow_id"])

    op.create_table(
        "case_assessment_versions",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("version_id", sa.String(length=128), nullable=False),
        sa.Column("case_id", sa.String(length=128), nullable=False),
        sa.Column("business_id", sa.String(length=128), nullable=False),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column("assessment_stage", sa.String(length=32), nullable=False),
        sa.Column("graph_version", sa.String(length=64), nullable=False),
        sa.Column("verification_id", sa.String(length=128), nullable=True),
        sa.Column("supersedes_version_id", sa.String(length=128), nullable=True),
        sa.Column("methodology_version", sa.String(length=32), nullable=False, server_default="1.3.0"),
        sa.Column("prompt_version", sa.String(length=32), nullable=False, server_default="1.0.0"),
        sa.Column("assessment_period_start", sa.String(length=32), nullable=True),
        sa.Column("assessment_period_end", sa.String(length=32), nullable=True),
        sa.Column("consistency_tier", sa.String(length=64), nullable=False, server_default="INSUFFICIENT_DATA"),
        sa.Column("business_profile_json", _jsonb(), nullable=False),
        sa.Column("exploration_manifest_json", _jsonb(), nullable=False),
        sa.Column("assessment_dimensions_json", _jsonb(), nullable=False),
        sa.Column("limitations_summary_json", _jsonb(), nullable=False),
        sa.Column("is_locked", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("calculated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["case_id"], ["case_assessments.case_id"]),
        sa.ForeignKeyConstraint(["verification_id"], ["verification_runs.verification_id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("version_id"),
        sa.UniqueConstraint("case_id", "version_number", name="uq_case_assessment_version"),
    )
    op.create_index("ix_case_assessment_versions_version_id", "case_assessment_versions", ["version_id"])
    op.create_index("ix_case_assessment_versions_case_id", "case_assessment_versions", ["case_id"])
    op.create_index("ix_case_assessment_versions_business_id", "case_assessment_versions", ["business_id"])
    op.create_index("ix_case_assessment_versions_verification_id", "case_assessment_versions", ["verification_id"])

    op.create_table(
        "case_metric_results",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("metric_result_id", sa.String(length=128), nullable=False),
        sa.Column("version_id", sa.String(length=128), nullable=False),
        sa.Column("business_id", sa.String(length=128), nullable=False),
        sa.Column("metric_code", sa.String(length=64), nullable=False),
        sa.Column("metric_name", sa.String(length=128), nullable=False),
        sa.Column("value_numeric", sa.Numeric(20, 6), nullable=True),
        sa.Column("value_json", _jsonb(), nullable=False),
        sa.Column("unit", sa.String(length=32), nullable=False),
        sa.Column("assessment_period", sa.String(length=64), nullable=False, server_default=""),
        sa.Column("calculation_status", sa.String(length=32), nullable=False),
        sa.Column("formula_applied", sa.Text(), nullable=False, server_default=""),
        sa.Column("limitations_json", _jsonb(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["version_id"], ["case_assessment_versions.version_id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("metric_result_id"),
    )
    op.create_index("ix_case_metric_results_metric_result_id", "case_metric_results", ["metric_result_id"])
    op.create_index("ix_case_metric_results_version_id", "case_metric_results", ["version_id"])
    op.create_index("ix_case_metric_results_business_id", "case_metric_results", ["business_id"])
    op.create_index("ix_case_metric_results_metric_code", "case_metric_results", ["metric_code"])

    op.create_table(
        "case_metric_evidence_refs",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("ref_id", sa.String(length=128), nullable=False),
        sa.Column("metric_result_id", sa.String(length=128), nullable=False),
        sa.Column("business_id", sa.String(length=128), nullable=False),
        sa.Column("neo4j_node_id", sa.String(length=128), nullable=True),
        sa.Column("neo4j_relationship_id", sa.String(length=256), nullable=True),
        sa.Column("source_document_id", sa.String(length=128), nullable=True),
        sa.Column("evidence_classification", sa.String(length=32), nullable=False),
        sa.Column("uncertainty_status", sa.String(length=32), nullable=False),
        sa.Column("verification_state", sa.String(length=32), nullable=False),
        sa.Column("role_in_metric", sa.String(length=64), nullable=False),
        sa.ForeignKeyConstraint(["metric_result_id"], ["case_metric_results.metric_result_id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("ref_id"),
    )
    op.create_index("ix_case_metric_evidence_refs_metric_result_id", "case_metric_evidence_refs", ["metric_result_id"])

    op.create_table(
        "case_domain_coverages",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("coverage_id", sa.String(length=128), nullable=False),
        sa.Column("version_id", sa.String(length=128), nullable=False),
        sa.Column("domain_name", sa.String(length=64), nullable=False),
        sa.Column("completeness_status", sa.String(length=32), nullable=False),
        sa.Column("missing_facts_json", _jsonb(), nullable=False),
        sa.Column("provenance_breakdown_json", _jsonb(), nullable=False),
        sa.ForeignKeyConstraint(["version_id"], ["case_assessment_versions.version_id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("coverage_id"),
    )
    op.create_index("ix_case_domain_coverages_version_id", "case_domain_coverages", ["version_id"])

    op.create_table(
        "case_revenue_period_coverages",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("period_id", sa.String(length=128), nullable=False),
        sa.Column("version_id", sa.String(length=128), nullable=False),
        sa.Column("year_month", sa.String(length=7), nullable=False),
        sa.Column("bank_statements_status", sa.String(length=32), nullable=False),
        sa.Column("upi_pos_status", sa.String(length=32), nullable=False),
        sa.Column("invoices_orders_status", sa.String(length=32), nullable=False),
        sa.Column("cash_sales_status", sa.String(length=32), nullable=False),
        sa.Column("applicable_channels_json", _jsonb(), nullable=False),
        sa.Column("month_classification", sa.String(length=32), nullable=False),
        sa.Column("observed_revenue", sa.Numeric(18, 2), nullable=False, server_default="0.00"),
        sa.ForeignKeyConstraint(["version_id"], ["case_assessment_versions.version_id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("period_id"),
    )
    op.create_index("ix_case_revenue_period_coverages_version_id", "case_revenue_period_coverages", ["version_id"])

    op.create_table(
        "case_calculation_assumptions",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("assumption_id", sa.String(length=128), nullable=False),
        sa.Column("version_id", sa.String(length=128), nullable=False),
        sa.Column("metric_code", sa.String(length=64), nullable=True),
        sa.Column("assumption_key", sa.String(length=128), nullable=False),
        sa.Column("assumption_value", sa.Text(), nullable=False),
        sa.Column("rationale", sa.Text(), nullable=False, server_default=""),
        sa.Column("is_limitation", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["version_id"], ["case_assessment_versions.version_id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("assumption_id"),
    )
    op.create_index("ix_case_calculation_assumptions_version_id", "case_calculation_assumptions", ["version_id"])

    op.create_table(
        "case_stress_scenarios",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("scenario_id", sa.String(length=128), nullable=False),
        sa.Column("version_id", sa.String(length=128), nullable=False),
        sa.Column("scenario_name", sa.String(length=128), nullable=False),
        sa.Column("parameters_json", _jsonb(), nullable=False),
        sa.Column("results_json", _jsonb(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["version_id"], ["case_assessment_versions.version_id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("scenario_id"),
    )
    op.create_index("ix_case_stress_scenarios_version_id", "case_stress_scenarios", ["version_id"])

    op.create_table(
        "case_assessment_findings",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("finding_id", sa.String(length=128), nullable=False),
        sa.Column("version_id", sa.String(length=128), nullable=False),
        sa.Column("category", sa.String(length=64), nullable=False),
        sa.Column("severity", sa.String(length=32), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("evidence_refs_json", _jsonb(), nullable=False),
        sa.Column("calculation_refs_json", _jsonb(), nullable=False),
        sa.Column("graph_version", sa.String(length=64), nullable=False),
        sa.Column("assumptions_json", _jsonb(), nullable=False),
        sa.Column("assessment_status", sa.String(length=32), nullable=False),
        sa.Column("explanation", sa.Text(), nullable=False),
        sa.Column("limitations_json", _jsonb(), nullable=False),
        sa.Column("recommended_next_action", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["version_id"], ["case_assessment_versions.version_id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("finding_id"),
    )
    op.create_index("ix_case_assessment_findings_version_id", "case_assessment_findings", ["version_id"])

    op.create_table(
        "case_scheme_evaluations",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("evaluation_id", sa.String(length=128), nullable=False),
        sa.Column("version_id", sa.String(length=128), nullable=False),
        sa.Column("scheme_code", sa.String(length=64), nullable=False),
        sa.Column("scheme_name", sa.String(length=256), nullable=False),
        sa.Column("jurisdiction", sa.String(length=32), nullable=False),
        sa.Column("rule_version", sa.String(length=32), nullable=False),
        sa.Column("source_reference", sa.Text(), nullable=False),
        sa.Column("last_verified_date", sa.String(length=32), nullable=False),
        sa.Column("applicant_eligibility_status", sa.String(length=32), nullable=False),
        sa.Column("facility_eligibility_status", sa.String(length=32), nullable=False),
        sa.Column("benefit_eligibility_status", sa.String(length=32), nullable=False),
        sa.Column("overall_status", sa.String(length=32), nullable=False),
        sa.Column("matched_conditions_json", _jsonb(), nullable=False),
        sa.Column("unmet_conditions_json", _jsonb(), nullable=False),
        sa.Column("missing_conditions_json", _jsonb(), nullable=False),
        sa.Column("required_documents_json", _jsonb(), nullable=False),
        sa.Column("explanation", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["version_id"], ["case_assessment_versions.version_id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("evaluation_id"),
    )
    op.create_index("ix_case_scheme_evaluations_version_id", "case_scheme_evaluations", ["version_id"])

    op.create_table(
        "case_dossier_versions",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("dossier_id", sa.String(length=128), nullable=False),
        sa.Column("case_id", sa.String(length=128), nullable=False),
        sa.Column("version_id", sa.String(length=128), nullable=False),
        sa.Column("business_id", sa.String(length=128), nullable=False),
        sa.Column("assessment_stage", sa.String(length=32), nullable=False),
        sa.Column("graph_version", sa.String(length=64), nullable=False),
        sa.Column("sections_json", _jsonb(), nullable=False),
        sa.Column("comparison_summary_json", _jsonb(), nullable=True),
        sa.Column("rendered_markdown", sa.Text(), nullable=False),
        sa.Column("generated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["case_id"], ["case_assessments.case_id"]),
        sa.ForeignKeyConstraint(["version_id"], ["case_assessment_versions.version_id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("dossier_id"),
        sa.UniqueConstraint("version_id"),
    )
    op.create_index("ix_case_dossier_versions_case_id", "case_dossier_versions", ["case_id"])

    op.create_table(
        "case_bravest_reassessments",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("reassessment_id", sa.String(length=128), nullable=False),
        sa.Column("case_id", sa.String(length=128), nullable=False),
        sa.Column("prior_version_id", sa.String(length=128), nullable=False),
        sa.Column("updated_version_id", sa.String(length=128), nullable=False),
        sa.Column("verification_id", sa.String(length=128), nullable=False),
        sa.Column("post_verification_unverified_node_ids_json", _jsonb(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["case_id"], ["case_assessments.case_id"]),
        sa.ForeignKeyConstraint(["prior_version_id"], ["case_assessment_versions.version_id"]),
        sa.ForeignKeyConstraint(["updated_version_id"], ["case_assessment_versions.version_id"]),
        sa.ForeignKeyConstraint(["verification_id"], ["verification_runs.verification_id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("reassessment_id"),
    )
    op.create_index("ix_case_bravest_reassessments_case_id", "case_bravest_reassessments", ["case_id"])

    op.create_table(
        "case_bravest_reassessment_items",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("item_id", sa.String(length=128), nullable=False),
        sa.Column("reassessment_id", sa.String(length=128), nullable=False),
        sa.Column("bravest_finding_id", sa.String(length=128), nullable=True),
        sa.Column("affected_metric_code", sa.String(length=64), nullable=False),
        sa.Column("recomputed", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("delta_json", _jsonb(), nullable=False),
        sa.ForeignKeyConstraint(["reassessment_id"], ["case_bravest_reassessments.reassessment_id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("item_id"),
    )

    op.create_table(
        "case_assessment_jobs",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("job_id", sa.String(length=128), nullable=False),
        sa.Column("case_id", sa.String(length=128), nullable=False),
        sa.Column("business_id", sa.String(length=128), nullable=False),
        sa.Column("job_type", sa.String(length=32), nullable=False),
        sa.Column("target_graph_version", sa.String(length=64), nullable=False),
        sa.Column("verification_id", sa.String(length=128), nullable=True),
        sa.Column("applicable_channels_json", _jsonb(), nullable=False),
        sa.Column("idempotency_key", sa.String(length=128), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="PENDING"),
        sa.Column("attempt_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("max_attempts", sa.Integer(), nullable=False, server_default="3"),
        sa.Column("next_run_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("locked_by", sa.String(length=128), nullable=True),
        sa.Column("locked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("heartbeat_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["case_id"], ["case_assessments.case_id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("job_id"),
        sa.UniqueConstraint("idempotency_key"),
    )
    op.create_index("ix_case_assessment_jobs_case_id", "case_assessment_jobs", ["case_id"])
    op.create_index("ix_case_assessment_jobs_status", "case_assessment_jobs", ["status"])
    op.create_index(
        "uq_active_case_job",
        "case_assessment_jobs",
        ["case_id", "job_type"],
        unique=True,
        postgresql_where=sa.text("status IN ('PENDING', 'CLAIMED', 'RUNNING', 'RETRY_WAIT')"),
    )

    # PostgreSQL-only immutability trigger on locked case_assessment_versions
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute(
            """
            CREATE OR REPLACE FUNCTION prevent_locked_case_version_mutation()
            RETURNS trigger AS $$
            BEGIN
                IF OLD.is_locked THEN
                    RAISE EXCEPTION 'Locked case_assessment_versions row (%) is immutable', OLD.version_id;
                END IF;
                RETURN NEW;
            END;
            $$ LANGUAGE plpgsql;

            CREATE TRIGGER trg_case_assessment_versions_immutable
            BEFORE UPDATE OR DELETE ON case_assessment_versions
            FOR EACH ROW
            EXECUTE FUNCTION prevent_locked_case_version_mutation();
            """
        )


def downgrade() -> None:
    """Drop Case Agent tables, triggers, and allocation constraints."""
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute("DROP TRIGGER IF EXISTS trg_case_assessment_versions_immutable ON case_assessment_versions;")
        op.execute("DROP FUNCTION IF EXISTS prevent_locked_case_version_mutation();")

    op.drop_index("uq_active_case_job", table_name="case_assessment_jobs")
    op.drop_table("case_assessment_jobs")
    op.drop_table("case_bravest_reassessment_items")
    op.drop_table("case_bravest_reassessments")
    op.drop_table("case_dossier_versions")
    op.drop_table("case_scheme_evaluations")
    op.drop_table("case_assessment_findings")
    op.drop_table("case_stress_scenarios")
    op.drop_table("case_calculation_assumptions")
    op.drop_table("case_revenue_period_coverages")
    op.drop_table("case_domain_coverages")
    op.drop_table("case_metric_evidence_refs")
    op.drop_table("case_metric_results")
    op.drop_table("case_assessment_versions")
    op.drop_table("case_assessments")
    op.drop_constraint("ck_allocation_positive", "transaction_allocations", type_="check")
    op.drop_constraint("uq_tx_inv_allocation", "transaction_allocations", type_="unique")
