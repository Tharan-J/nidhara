"""Mobile-to-Admin data propagation acceptance test against real PostgreSQL."""

from datetime import datetime, timezone
import uuid
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models import EvidenceRunRecord, IntakePackageRecord, LLMUsageRecord
from app.main import app

client = TestClient(app)


def test_mobile_to_admin_data_propagation(monkeypatch):
    settings = get_settings()
    if not settings.database_url:
        pytest.skip("PostgreSQL database_url not configured")

    monkeypatch.setenv("NIDHARA_AUTH_SECRET", "test-m2a-secret")
    monkeypatch.setenv("NIDHARA_ADMIN_PASSWORD", "NidharaAdmin!2026")

    tok = client.post(
        "/api/v1/auth/login",
        json={"username": "admin@nidhara.in", "password": "NidharaAdmin!2026"},
    ).json()["access_token"]
    headers = {"Authorization": f"Bearer {tok}"}

    before_summary = client.get("/api/v1/admin/dashboard/summary", headers=headers).json()

    suffix = uuid.uuid4().hex[:8]
    biz_id = f"biz_m2a_{suffix}"
    wf_id = f"wf_m2a_{suffix}"
    pkg_id = f"pkg_m2a_{suffix}"
    engine = create_engine(settings.database_url)

    try:
        with Session(engine) as db:
            db.execute(
                text(
                    "INSERT INTO business_workflows (workflow_id, business_id, workflow_mode, overall_status, "
                    "evidence_stage_status, initial_case_stage_status, verification_stage_status, final_case_stage_status, "
                    "is_active, created_at, updated_at) "
                    "VALUES (:wf_id, :biz_id, 'STANDARD', 'RUNNING', 'PENDING', 'PENDING', 'PENDING', 'PENDING', true, :now, :now)"
                ),
                {"wf_id": wf_id, "biz_id": biz_id, "now": datetime.now(timezone.utc)},
            )
            db.add(
                IntakePackageRecord(
                    package_id=pkg_id,
                    workflow_id=wf_id,
                    business_id=biz_id,
                    payload_json={"business_id": biz_id, "business_name": "Synthetic Mobile MSME"},
                )
            )
            db.add(
                EvidenceRunRecord(
                    workflow_id=wf_id,
                    business_id=biz_id,
                    status="COMPLETED",
                )
            )
            db.execute(
                text(
                    "INSERT INTO llm_usage_records (workflow_id, business_id, agent_name, provider, model, prompt_tokens, completion_tokens, total_tokens, created_at) "
                    "VALUES (:wf_id, :biz_id, 'EVIDENCE_AGENT', 'google_genai', 'gemini-3.5-flash-lite', 120, 45, 165, :now)"
                ),
                {"wf_id": wf_id, "biz_id": biz_id, "now": datetime.now(timezone.utc)},
            )
            db.commit()

        after_summary = client.get("/api/v1/admin/dashboard/summary", headers=headers).json()
        assert after_summary["total_msmes"] == before_summary["total_msmes"] + 1

        biz_list = client.get(f"/api/v1/admin/businesses?search={biz_id}", headers=headers).json()["businesses"]
        assert any(b["business_id"] == biz_id for b in biz_list)

        execs = client.get("/api/v1/admin/agents/executions", headers=headers).json()["executions"]
        assert any(e["execution_id"] == wf_id and e["agent_name"] == "EVIDENCE_AGENT" for e in execs)

        usage = client.get("/api/v1/admin/llm-usage", headers=headers).json()
        assert any(r["workflow_id"] == wf_id and r["total_tokens"] == 165 for r in usage["records"])
    finally:
        with Session(engine) as db:
            db.query(LLMUsageRecord).filter_by(workflow_id=wf_id).delete()
            db.query(EvidenceRunRecord).filter_by(workflow_id=wf_id).delete()
            db.query(IntakePackageRecord).filter_by(package_id=pkg_id).delete()
            db.execute(text("DELETE FROM business_workflows WHERE workflow_id = :wf_id"), {"wf_id": wf_id})
            db.commit()
        engine.dispose()
