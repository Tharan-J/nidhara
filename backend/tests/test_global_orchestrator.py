"""Acceptance tests for GlobalOrchestrator, GlobalResourceManager, and /api/v1/orchestrator."""

import uuid
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.global_workflow_models import GlobalWorkflowORM
from app.main import app
from app.orchestrator.global_state_manager import GlobalStateManager
from app.orchestrator.resource_manager import BudgetExceededError, GlobalResourceManager, ResourceLimits
from app.schemas.global_workflow import GlobalWorkflowStatus, GlobalWorkflowType

client = TestClient(app)


def test_orchestrator_api_workflow_security_and_usage(monkeypatch):
    settings = get_settings()
    if not settings.database_url:
        pytest.skip("PostgreSQL database_url not configured")

    monkeypatch.setenv("NIDHARA_AUTH_SECRET", "test-orch-secret")
    monkeypatch.setenv("NIDHARA_BIZ1_PASSWORD", "NidharaBiz1!2026")
    monkeypatch.setenv("NIDHARA_ADMIN_PASSWORD", "NidharaAdmin!2026")

    biz_login = client.post("/api/v1/auth/login", json={"username": "biz1@nidhara.in", "password": "NidharaBiz1!2026"})
    assert biz_login.status_code == 200
    biz_headers = {"Authorization": f"Bearer {biz_login.json()['access_token']}"}

    admin_login = client.post("/api/v1/auth/login", json={"username": "admin@nidhara.in", "password": "NidharaAdmin!2026"})
    assert admin_login.status_code == 200
    admin_headers = {"Authorization": f"Bearer {admin_login.json()['access_token']}"}

    suffix = uuid.uuid4().hex[:8]
    created_ids: list[str] = []
    try:
        # 1. Business owner creates & executes a global workflow
        resp = client.post(
            "/api/v1/orchestrator/workflows",
            headers=biz_headers,
            json={
                "request_id": f"orch_req_{suffix}",
                "workflow_type": "CREDIT_READINESS_ASSESSMENT",
                "business_id": "biz_1",
                "idempotency_key": f"orch_idem_{suffix}",
            },
        )
        assert resp.status_code == 200
        wf = resp.json()
        gwf_id = wf["global_workflow_id"]
        created_ids.append(gwf_id)
        assert wf["status"] == "COMPLETED"
        assert wf["case_workflow_id"] is not None

        # 2. Retrieve status, events, and usage
        assert client.get(f"/api/v1/orchestrator/workflows/{gwf_id}", headers=biz_headers).status_code == 200
        assert client.get(f"/api/v1/orchestrator/workflows/{gwf_id}/events", headers=biz_headers).status_code == 200
        usage = client.get(f"/api/v1/orchestrator/workflows/{gwf_id}/usage", headers=biz_headers)
        assert usage.status_code == 200
        assert usage.json()["cost_status"] == "UNKNOWN_PRICING_UNCONFIGURED"

        # 3. Cross-business access & admin impersonation rejected
        assert client.post(
            "/api/v1/orchestrator/workflows",
            headers=biz_headers,
            json={"request_id": "cross", "workflow_type": "CREDIT_READINESS_ASSESSMENT", "business_id": "biz_2"},
        ).status_code == 403
        assert client.get("/api/v1/orchestrator/admin/workflows", headers=biz_headers).status_code == 403

        # 4. Admin monitoring & independent scheme investigation
        assert client.get("/api/v1/orchestrator/admin/workflows", headers=admin_headers).status_code == 200
        sch = client.post(f"/api/v1/orchestrator/schemes/investigate?request_id=sch_{suffix}", headers=admin_headers)
        assert sch.status_code == 200
        created_ids.append(sch.json()["global_workflow_id"])
    finally:
        engine = create_engine(settings.database_url)
        with Session(engine) as db:
            for gid in created_ids:
                db.query(GlobalWorkflowORM).filter_by(global_workflow_id=gid).delete()
            db.commit()
        engine.dispose()


def test_resource_manager_budget_enforcement():
    settings = get_settings()
    if not settings.database_url:
        pytest.skip("PostgreSQL database_url not configured")

    engine = create_engine(settings.database_url)
    gwf_id = None
    try:
        with Session(engine) as db:
            mgr = GlobalStateManager(db)
            wf = mgr.create_workflow(
                request_id=f"bud_{uuid.uuid4().hex[:6]}",
                workflow_type=GlobalWorkflowType.CREDIT_READINESS_ASSESSMENT,
                initiating_actor="owner_1",
                business_id="biz_1",
                token_budget_limit=500,
            )
            gwf_id = wf.global_workflow_id
            wf = mgr.start_workflow(gwf_id, active_agent="CASE_AGENT")
            wf = mgr.record_agent_execution(gwf_id, agent_name="CASE_AGENT", tokens_used_delta=600)
            rm = GlobalResourceManager(ResourceLimits(max_tokens_per_workflow=1000))
            with pytest.raises(BudgetExceededError):
                rm.check_dispatch_budget(wf)
            wf = mgr.record_budget_exceeded(gwf_id, actor="GLOBAL_ORCHESTRATOR")
            assert wf.status == GlobalWorkflowStatus.BUDGET_EXCEEDED
            db.commit()
    finally:
        if gwf_id:
            with Session(engine) as db:
                db.query(GlobalWorkflowORM).filter_by(global_workflow_id=gwf_id).delete()
                db.commit()
        engine.dispose()
