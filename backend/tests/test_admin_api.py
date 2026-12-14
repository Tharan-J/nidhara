"""Tests for unified /api/v1/admin/* endpoints and server-side admin authorization."""

from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)


def test_admin_endpoints_reject_unauthenticated_and_forged_headers():
    forged = {"X-Admin-Id": "attacker", "X-Admin-Role": "SUPER_ADMIN"}
    for path in [
        "/api/v1/admin/dashboard/summary",
        "/api/v1/admin/dashboard/business-journey",
        "/api/v1/admin/dashboard/pending-actions",
        "/api/v1/admin/businesses",
        "/api/v1/admin/llm-usage",
        "/api/v1/admin/audit-logs",
        "/api/v1/admin/system/health",
    ]:
        assert client.get(path).status_code == 403
        assert client.get(path, headers=forged).status_code == 403


def test_admin_endpoints_succeed_with_authenticated_admin_token(monkeypatch):
    monkeypatch.setenv("NIDHARA_AUTH_SECRET", "test-admin-secret")
    monkeypatch.setenv("NIDHARA_ADMIN_PASSWORD", "NidharaAdmin!2026")

    login = client.post(
        "/api/v1/auth/login",
        json={"username": "admin@nidhara.in", "password": "NidharaAdmin!2026"},
    )
    assert login.status_code == 200
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    health = client.get("/api/v1/admin/system/health", headers=headers)
    assert health.status_code == 200
    assert health.json()["status"] == "ok"

    summary = client.get("/api/v1/admin/dashboard/summary", headers=headers)
    assert summary.status_code == 200
    assert "total_msmes" in summary.json()

    what_if = client.post(
        "/api/v1/case/what-if",
        json={"scheme_id": "cgtmse_cgs", "baseline_context": {"turnover_inr": 25000000}, "assumptions": {}},
    )
    assert what_if.status_code == 200
    assert what_if.json()["simulated"] is True


def test_case_admin_review_decision_lifecycle(monkeypatch):
    import uuid
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    from app.core.config import get_settings
    from app.db.case_agent_models import CaseAdminReviewORM

    settings = get_settings()
    if not settings.database_url:
        return

    monkeypatch.setenv("NIDHARA_AUTH_SECRET", "test-admin-secret")
    monkeypatch.setenv("NIDHARA_ADMIN_PASSWORD", "NidharaAdmin!2026")
    tok = client.post(
        "/api/v1/auth/login",
        json={"username": "admin@nidhara.in", "password": "NidharaAdmin!2026"},
    ).json()["access_token"]
    headers = {"Authorization": f"Bearer {tok}"}

    rev_id = f"rev_test_{uuid.uuid4().hex[:8]}"
    engine = create_engine(settings.database_url)
    try:
        with Session(engine) as db:
            db.add(
                CaseAdminReviewORM(
                    review_request_id=rev_id,
                    scheme_id="synth_scheme",
                    candidate_version_id="v1.0-synth",
                    status="PENDING_REVIEW",
                    revision=1,
                    decision_history_json=[],
                )
            )
            db.commit()

        # Empty reason rejected (400)
        bad = client.post(
            f"/api/v1/case/admin/reviews/{rev_id}/decision",
            headers=headers,
            json={"decision_type": "APPROVE", "expected_revision": 1, "reason": "  ", "idempotency_key": "k1"},
        )
        assert bad.status_code == 400

        # Valid approval (200)
        ok = client.post(
            f"/api/v1/case/admin/reviews/{rev_id}/decision",
            headers=headers,
            json={"decision_type": "APPROVE", "expected_revision": 1, "reason": "Verified", "idempotency_key": "k1"},
        )
        assert ok.status_code == 200
        assert ok.json()["status"] == "APPROVED"
        assert ok.json()["revision"] == 2

        # Idempotent replay (200)
        replay = client.post(
            f"/api/v1/case/admin/reviews/{rev_id}/decision",
            headers=headers,
            json={"decision_type": "APPROVE", "expected_revision": 1, "reason": "Verified", "idempotency_key": "k1"},
        )
        assert replay.status_code == 200
        assert replay.json()["idempotent_replay"] is True

        # Stale revision (409)
        stale = client.post(
            f"/api/v1/case/admin/reviews/{rev_id}/decision",
            headers=headers,
            json={"decision_type": "REJECT", "expected_revision": 1, "reason": "Stale", "idempotency_key": "k2"},
        )
        assert stale.status_code == 409
    finally:
        with Session(engine) as db:
            db.query(CaseAdminReviewORM).filter_by(review_request_id=rev_id).delete()
            db.commit()
        engine.dispose()
