"""Workflow repair foundation: BusinessWorkflowRecord, AgentTaskDependencyRecord, and safe backfill.

Revision ID: 0015
Revises: 0014
Create Date: 2026-12-08 16:05:00.000000
"""

from __future__ import annotations

from datetime import datetime, timezone
from alembic import op
import sqlalchemy as sa

revision = "0015"
down_revision = "0014"
branch_labels = None
depends_on = None

_WORKFLOW_TABLES = (
    "intake_sessions",
    "intake_packages",
    "evidence_runs",
    "verification_runs",
    "case_assessments",
    "clarification_requests",
    "agent_tasks",
)


def _backfill_business_workflows() -> None:
    """Backfill all distinct workflow_ids across 7 workflow tables before adding FK constraints."""
    bind = op.get_bind()
    now = datetime.now(timezone.utc)

    # Priority order for resolving business_id
    ordered_sources = (
        ("intake_sessions", "updated_at", "created_at"),
        ("evidence_runs", "updated_at", "created_at"),
        ("verification_runs", "updated_at", "created_at"),
        ("case_assessments", "updated_at", "created_at"),
        ("intake_packages", "created_at", "created_at"),
        ("clarification_requests", "created_at", "created_at"),
        ("agent_tasks", "updated_at", "created_at"),
    )

    wf_meta: dict[str, tuple[str, datetime]] = {}
    for tbl, upd_col, crt_col in ordered_sources:
        rows = bind.execute(
            sa.text(f"SELECT workflow_id, business_id, {upd_col}, {crt_col} FROM {tbl}")
        ).fetchall()
        for wf_id, biz_id, upd_ts, crt_ts in rows:
            if not wf_id:
                continue
            clean_biz = str(biz_id).strip() if biz_id and str(biz_id).strip() else ""
            ts = upd_ts or crt_ts or now
            if wf_id not in wf_meta:
                wf_meta[wf_id] = (clean_biz, ts)
            elif not wf_meta[wf_id][0] and clean_biz:
                wf_meta[wf_id] = (clean_biz, ts)

    # Pick at most one active workflow per non-orphan business_id (newest by timestamp)
    newest_by_biz: dict[str, str] = {}
    newest_ts_by_biz: dict[str, datetime] = {}
    for wf_id, (biz_id, ts) in wf_meta.items():
        if not biz_id or biz_id == "__ORPHANED_LEGACY__":
            continue
        prev_ts = newest_ts_by_biz.get(biz_id)
        if prev_ts is None or str(ts) > str(prev_ts):
            newest_ts_by_biz[biz_id] = ts
            newest_by_biz[biz_id] = wf_id

    for wf_id, (biz_id, ts) in wf_meta.items():
        if not biz_id:
            final_biz = "__ORPHANED_LEGACY__"
            is_active = False
            overall = "ORPHANED_LEGACY"
        else:
            final_biz = biz_id
            is_active = newest_by_biz.get(biz_id) == wf_id
            overall = "INTAKE_IN_PROGRESS" if is_active else "LEGACY_BACKFILLED"

        bind.execute(
            sa.text(
                """
                INSERT INTO business_workflows (
                    workflow_id, business_id, workflow_mode, overall_status,
                    evidence_stage_status, initial_case_stage_status,
                    verification_stage_status, final_case_stage_status,
                    is_active, created_at, updated_at
                ) VALUES (
                    :wf_id, :biz_id, 'FIRST_TIME', :overall,
                    'NOT_STARTED', 'NOT_STARTED', 'NOT_STARTED', 'NOT_STARTED',
                    :is_active, :ts, :ts
                )
                """
            ),
            {"wf_id": wf_id, "biz_id": final_biz, "overall": overall, "is_active": is_active, "ts": ts},
        )

    # Post-backfill validation: ensure zero unmapped workflow_ids exist
    for tbl in _WORKFLOW_TABLES:
        unmapped = bind.execute(
            sa.text(
                f"SELECT COUNT(*) FROM {tbl} t WHERE NOT EXISTS "
                "(SELECT 1 FROM business_workflows bw WHERE bw.workflow_id = t.workflow_id)"
            )
        ).scalar()
        if unmapped and int(unmapped) > 0:
            raise RuntimeError(f"Backfill validation failed: {unmapped} unmapped workflow_id rows in {tbl}.")


def upgrade() -> None:
    """Create business_workflows, agent_task_dependencies, and extend tasks/clarifications/notifications."""
    op.create_table(
        "business_workflows",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("workflow_id", sa.String(length=128), nullable=False),
        sa.Column("business_id", sa.String(length=128), nullable=False),
        sa.Column("workflow_mode", sa.String(length=32), server_default="FIRST_TIME", nullable=False),
        sa.Column("overall_status", sa.String(length=48), server_default="INTAKE_IN_PROGRESS", nullable=False),
        sa.Column("evidence_stage_status", sa.String(length=32), server_default="NOT_STARTED", nullable=False),
        sa.Column("initial_case_stage_status", sa.String(length=32), server_default="NOT_STARTED", nullable=False),
        sa.Column("verification_stage_status", sa.String(length=32), server_default="NOT_STARTED", nullable=False),
        sa.Column("final_case_stage_status", sa.String(length=32), server_default="NOT_STARTED", nullable=False),
        sa.Column("active_graph_version", sa.String(length=64), nullable=True),
        sa.Column("active_verification_id", sa.String(length=128), nullable=True),
        sa.Column("active_case_id", sa.String(length=128), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("superseded_by_workflow_id", sa.String(length=128), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("workflow_id", name="uq_business_workflows_workflow_id"),
        sa.ForeignKeyConstraint(["superseded_by_workflow_id"], ["business_workflows.workflow_id"], ondelete="SET NULL"),
        sa.CheckConstraint("business_id <> '__ORPHANED_LEGACY__' OR is_active = false", name="ck_orphan_workflow_inactive"),
    )
    op.create_index("ix_business_workflows_business_id", "business_workflows", ["business_id"])
    op.create_index("ix_business_workflows_overall_status", "business_workflows", ["overall_status"])
    op.create_index(
        "uq_active_business_workflow",
        "business_workflows",
        ["business_id"],
        unique=True,
        postgresql_where=sa.text("is_active IS TRUE"),
        sqlite_where=sa.text("is_active = 1"),
    )

    op.add_column("agent_tasks", sa.Column("parent_task_id", sa.String(length=128), nullable=True))
    op.add_column("agent_tasks", sa.Column("workflow_stage", sa.String(length=32), nullable=True))
    op.create_index("ix_agent_tasks_parent_task_id", "agent_tasks", ["parent_task_id"])
    op.create_index("ix_agent_tasks_workflow_stage", "agent_tasks", ["workflow_stage"])
    op.create_foreign_key(
        "fk_agent_tasks_parent_task_id",
        "agent_tasks",
        "agent_tasks",
        ["parent_task_id"],
        ["task_id"],
        ondelete="SET NULL",
    )
    op.drop_index("uq_active_agent_task", table_name="agent_tasks")
    op.create_index(
        "uq_active_agent_task",
        "agent_tasks",
        ["idempotency_key"],
        unique=True,
        postgresql_where=sa.text("status IN ('WAITING_DEPENDENCY', 'PENDING', 'CLAIMED', 'RUNNING', 'RETRY_WAIT')"),
        sqlite_where=sa.text("status IN ('WAITING_DEPENDENCY', 'PENDING', 'CLAIMED', 'RUNNING', 'RETRY_WAIT')"),
    )

    op.create_table(
        "agent_task_dependencies",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("dependent_task_id", sa.String(length=128), nullable=False),
        sa.Column("prerequisite_task_id", sa.String(length=128), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["dependent_task_id"], ["agent_tasks.task_id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["prerequisite_task_id"], ["agent_tasks.task_id"], ondelete="CASCADE"),
        sa.UniqueConstraint("dependent_task_id", "prerequisite_task_id", name="uq_task_dependency_edge"),
        sa.CheckConstraint("dependent_task_id <> prerequisite_task_id", name="ck_no_self_task_dependency"),
    )
    op.create_index("ix_agent_task_dependencies_dependent_task_id", "agent_task_dependencies", ["dependent_task_id"])
    op.create_index("ix_agent_task_dependencies_prerequisite_task_id", "agent_task_dependencies", ["prerequisite_task_id"])

    op.add_column("clarification_requests", sa.Column("originating_agent_task_id", sa.String(length=128), nullable=True))
    op.add_column("clarification_requests", sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True))
    op.create_index("ix_clarification_requests_originating_agent_task_id", "clarification_requests", ["originating_agent_task_id"])
    op.create_foreign_key(
        "fk_clarification_requests_originating_agent_task_id",
        "clarification_requests",
        "agent_tasks",
        ["originating_agent_task_id"],
        ["task_id"],
        ondelete="SET NULL",
    )

    op.add_column("intake_notification_events", sa.Column("clarification_id", sa.String(length=128), nullable=True))
    op.create_index("ix_intake_notification_events_clarification_id", "intake_notification_events", ["clarification_id"])
    op.create_foreign_key(
        "fk_intake_notification_events_clarification_id",
        "intake_notification_events",
        "clarification_requests",
        ["clarification_id"],
        ["clarification_id"],
        ondelete="SET NULL",
    )

    _backfill_business_workflows()

    for tbl in _WORKFLOW_TABLES:
        op.create_foreign_key(
            f"fk_{tbl}_workflow_id",
            tbl,
            "business_workflows",
            ["workflow_id"],
            ["workflow_id"],
            ondelete="RESTRICT",
        )


def downgrade() -> None:
    """Revert workflow repair foundation."""
    for tbl in reversed(_WORKFLOW_TABLES):
        op.drop_constraint(f"fk_{tbl}_workflow_id", tbl, type_="foreignkey")

    op.drop_constraint("fk_intake_notification_events_clarification_id", "intake_notification_events", type_="foreignkey")
    op.drop_index("ix_intake_notification_events_clarification_id", table_name="intake_notification_events")
    op.drop_column("intake_notification_events", "clarification_id")

    op.drop_constraint("fk_clarification_requests_originating_agent_task_id", "clarification_requests", type_="foreignkey")
    op.drop_index("ix_clarification_requests_originating_agent_task_id", table_name="clarification_requests")
    op.drop_column("clarification_requests", "expires_at")
    op.drop_column("clarification_requests", "originating_agent_task_id")

    op.drop_table("agent_task_dependencies")

    op.drop_index("uq_active_agent_task", table_name="agent_tasks")
    op.create_index(
        "uq_active_agent_task",
        "agent_tasks",
        ["idempotency_key"],
        unique=True,
        postgresql_where=sa.text("status IN ('PENDING', 'CLAIMED', 'RUNNING', 'RETRY_WAIT')"),
        sqlite_where=sa.text("status IN ('PENDING', 'CLAIMED', 'RUNNING', 'RETRY_WAIT')"),
    )
    op.drop_constraint("fk_agent_tasks_parent_task_id", "agent_tasks", type_="foreignkey")
    op.drop_index("ix_agent_tasks_workflow_stage", table_name="agent_tasks")
    op.drop_index("ix_agent_tasks_parent_task_id", table_name="agent_tasks")
    op.drop_column("agent_tasks", "workflow_stage")
    op.drop_column("agent_tasks", "parent_task_id")

    op.drop_table("business_workflows")
