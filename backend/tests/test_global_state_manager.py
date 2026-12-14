"""Milestone 1: Real PostgreSQL & multi-process tests for GlobalStateManager."""

import subprocess
import sys
import uuid
import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.global_workflow_models import GlobalWorkflowORM
from app.db.models import AuditEventRecord
from app.orchestrator.global_state_manager import (
    GlobalStateManager,
    InvalidTransitionError,
    OwnershipError,
    StaleRevisionError,
)
from app.schemas.global_workflow import GlobalWorkflowStatus, GlobalWorkflowType


def test_global_state_manager_lifecycle_concurrency_and_ownership():
    settings = get_settings()
    if not settings.database_url:
        pytest.skip("PostgreSQL database_url not configured")

    engine = create_engine(settings.database_url)
    suffix = uuid.uuid4().hex[:8]
    idem_key = f"idem_gwf_{suffix}"
    created_ids: list[str] = []

    try:
        with Session(engine) as db:
            mgr = GlobalStateManager(db)

            # 1. Creation & idempotency
            wf = mgr.create_workflow(
                request_id=f"req_{suffix}",
                workflow_type=GlobalWorkflowType.CREDIT_READINESS_ASSESSMENT,
                initiating_actor="owner_biz_1",
                business_id="biz_1",
                idempotency_key=idem_key,
            )
            created_ids.append(wf.global_workflow_id)
            dup = mgr.create_workflow(
                request_id=f"req_{suffix}",
                workflow_type=GlobalWorkflowType.CREDIT_READINESS_ASSESSMENT,
                initiating_actor="owner_biz_1",
                business_id="biz_1",
                idempotency_key=idem_key,
            )
            assert dup.global_workflow_id == wf.global_workflow_id

            # 2. Start & invalid transition
            wf = mgr.start_workflow(wf.global_workflow_id, active_agent="EVIDENCE_AGENT", expected_revision=1)
            assert wf.status == GlobalWorkflowStatus.RUNNING
            assert wf.revision == 2

            # Stale revision rejected
            with pytest.raises(StaleRevisionError):
                mgr.update_stage(wf.global_workflow_id, stage="VERIFICATION", active_agent="VERIFICATION_AGENT", expected_revision=1)

            # 3. Multiple pending clarifications & owner pause/resume
            wf = mgr.pause_for_owner(
                wf.global_workflow_id,
                clarification_ids=["clar_1", "clar_2"],
                reason="Need invoice clarification",
                expected_revision=wf.revision,
            )
            assert wf.status == GlobalWorkflowStatus.WAITING_FOR_OWNER
            assert wf.pending_clarification_ids == ["clar_1", "clar_2"]

            # Cross-business resume rejected
            with pytest.raises(OwnershipError):
                mgr.resume_workflow(
                    wf.global_workflow_id,
                    actor_id="owner_biz_2",
                    actor_role="BUSINESS_OWNER",
                    actor_business_id="biz_2",
                )

            # Authorized owner resume
            wf = mgr.resume_workflow(
                wf.global_workflow_id,
                actor_id="owner_biz_1",
                actor_role="BUSINESS_OWNER",
                actor_business_id="biz_1",
                resolved_clarification_ids=["clar_1"],
            )
            assert wf.status == GlobalWorkflowStatus.RUNNING
            assert wf.pending_clarification_ids == ["clar_2"]

            # 4. Partial completion -> complete -> terminal transition rejected
            wf = mgr.record_partial_completion(wf.global_workflow_id, actor="CASE_AGENT", reason="Partial dossier")
            assert wf.status == GlobalWorkflowStatus.PARTIALLY_COMPLETED
            wf = mgr.complete_workflow(wf.global_workflow_id, actor="CASE_AGENT")
            assert wf.status == GlobalWorkflowStatus.COMPLETED

            with pytest.raises(InvalidTransitionError):
                mgr.cancel_workflow(wf.global_workflow_id, actor="CASE_AGENT", reason="Too late")

            # 5. Independent scheme workflow (business_id=None)
            scheme_wf = mgr.create_workflow(
                request_id=f"req_scheme_{suffix}",
                workflow_type=GlobalWorkflowType.SCHEME_INVESTIGATION,
                initiating_actor="CASE_AGENT",
                business_id=None,
            )
            created_ids.append(scheme_wf.global_workflow_id)
            scheme_wf = mgr.start_workflow(scheme_wf.global_workflow_id, active_agent="CASE_AGENT")
            scheme_wf = mgr.pause_for_admin(
                scheme_wf.global_workflow_id,
                admin_review_id="rev_synth_1",
                reason="Awaiting admin review",
            )
            assert scheme_wf.status == GlobalWorkflowStatus.WAITING_FOR_ADMIN
            with pytest.raises(OwnershipError):
                mgr.resume_workflow(
                    scheme_wf.global_workflow_id,
                    actor_id="owner_biz_1",
                    actor_role="BUSINESS_OWNER",
                    actor_business_id="biz_1",
                )

            db.commit()

            # Verify persisted state
            persisted = mgr.get_workflow(wf.global_workflow_id)
            assert persisted.status == GlobalWorkflowStatus.COMPLETED
    finally:
        with Session(engine) as cleanup:
            for gid in created_ids:
                cleanup.query(AuditEventRecord).filter_by(workflow_id=gid).delete()
                cleanup.query(GlobalWorkflowORM).filter_by(global_workflow_id=gid).delete()
            cleanup.commit()
        engine.dispose()


def test_global_workflow_multiprocess_recovery():
    settings = get_settings()
    if not settings.database_url:
        pytest.skip("PostgreSQL database_url not configured")

    suffix = uuid.uuid4().hex[:8]
    script = (
        "from sqlalchemy import create_engine; from sqlalchemy.orm import Session; "
        "from app.core.config import get_settings; "
        "from app.orchestrator.global_state_manager import GlobalStateManager; "
        "from app.schemas.global_workflow import GlobalWorkflowType; "
        "eng = create_engine(get_settings().database_url); "
        "db = Session(eng); mgr = GlobalStateManager(db); "
        f"wf = mgr.create_workflow(request_id='mp_{suffix}', workflow_type=GlobalWorkflowType.OWNER_CLARIFICATION, initiating_actor='owner_1', business_id='biz_mp'); "
        "wf = mgr.start_workflow(wf.global_workflow_id, active_agent='VERIFICATION_AGENT'); "
        "wf = mgr.pause_for_owner(wf.global_workflow_id, clarification_ids=['clar_mp'], reason='Cross-process pause'); "
        "db.commit(); print(wf.global_workflow_id); db.close(); eng.dispose()"
    )
    proc = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True, check=True)
    gwf_id = proc.stdout.strip().splitlines()[-1]

    engine = create_engine(settings.database_url)
    try:
        with Session(engine) as db:
            mgr = GlobalStateManager(db)
            incomplete = [w.global_workflow_id for w in mgr.list_incomplete_workflows(business_id="biz_mp")]
            assert gwf_id in incomplete
            resumed = mgr.resume_workflow(
                gwf_id,
                actor_id="owner_1",
                actor_role="BUSINESS_OWNER",
                actor_business_id="biz_mp",
                resolved_clarification_ids=["clar_mp"],
            )
            assert resumed.status == GlobalWorkflowStatus.RUNNING
            assert resumed.pending_clarification_ids == []
            db.commit()
    finally:
        with Session(engine) as cleanup:
            cleanup.query(AuditEventRecord).filter_by(workflow_id=gwf_id).delete()
            cleanup.query(GlobalWorkflowORM).filter_by(global_workflow_id=gwf_id).delete()
            cleanup.commit()
        engine.dispose()
