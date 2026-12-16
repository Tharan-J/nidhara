import uuid
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.core.auth import create_admin_token
from app.core.config import settings
from app.db.models import Business
from app.db.session import SessionLocal
from app.main import app


def _auth_headers() -> dict[str, str]:
    token = create_admin_token(email="admin@test.local", role="ADMIN")
    return {"Authorization": f"Bearer {token}"}


def test_admin_routes_require_auth():
    client = TestClient(app)
    for path in (
        "/api/v1/admin/dashboard/summary",
        "/api/v1/admin/businesses",
        "/api/v1/admin/workflows",
        "/api/v1/admin/llm-usage",
        "/api/v1/admin/system/health",
        "/api/v1/admin/conversations",
    ):
        r = client.get(path)
        assert r.status_code == 401, f"{path} returned {r.status_code}"


def test_admin_login_and_me():
    client = TestClient(app)
    with patch.object(settings, "ADMIN_LOGIN_EMAIL", "ops@nidhara.in"), patch.object(
        settings, "ADMIN_PASSWORD", "SecretPass!99"
    ):
        bad = client.post(
            "/api/v1/auth/login",
            json={"email": "ops@nidhara.in", "password": "wrong"},
        )
        assert bad.status_code == 401

        ok = client.post(
            "/api/v1/auth/login",
            json={"email": "ops@nidhara.in", "password": "SecretPass!99"},
        )
        assert ok.status_code == 200
        token = ok.json()["access_token"]

        me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
        assert me.status_code == 200
        assert me.json()["email"] == "ops@nidhara.in"
        assert me.json()["role"] == "ADMIN"


def test_admin_dashboard_businesses_graph_llm_and_health():
    client = TestClient(app)
    headers = _auth_headers()

    uid = uuid.uuid4()
    db = SessionLocal()
    try:
        db.add(Business(user_id=uid, name="Phase5 Test Biz", owner_name="Tester", sector="tailoring"))
        db.commit()

        dash = client.get("/api/v1/admin/dashboard/summary", headers=headers)
        assert dash.status_code == 200
        assert dash.json()["postgres_ok"] is True

        biz_list = client.get("/api/v1/admin/businesses", params={"search": "Phase5 Test Biz"}, headers=headers)
        assert biz_list.status_code == 200
        assert any(b["user_id"] == str(uid) for b in biz_list.json()["businesses"])

        biz_detail = client.get(f"/api/v1/admin/businesses/{uid}", headers=headers)
        assert biz_detail.status_code == 200
        assert biz_detail.json()["profile"]["name"] == "Phase5 Test Biz"

        graph = client.get(f"/api/v1/admin/operations/graph/{uid}", headers=headers)
        assert graph.status_code == 200
        assert graph.json()["read_only"] is True
        assert "T1_source_attested" in graph.json()["tier_breakdown"]["counts"]

        llm = client.get("/api/v1/admin/llm-usage", headers=headers)
        assert llm.status_code == 200
        assert "by_agent" in llm.json()
        assert llm.json()["sarvam_observability"]["instrumented"] is False

        health = client.get("/api/v1/admin/system/health", headers=headers)
        assert health.status_code == 200
        assert health.json()["postgres_ok"] is True
        assert health.json()["alembic_version"] == "0006"
    finally:
        db.query(Business).filter(Business.user_id == uid).delete()
        db.commit()
        db.close()
