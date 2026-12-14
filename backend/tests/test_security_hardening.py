"""Security hardening regression tests for NIDHARA Admin & Auth."""

import os
from fastapi.testclient import TestClient
from app.main import app
from app.api.v1 import auth as auth_router


def test_security_auth_rbac_rate_limit_and_logout(monkeypatch):
    monkeypatch.setenv("NIDHARA_ADMIN_PASSWORD", "NidharaAdmin!2026")
    auth_router._FAILED_ATTEMPTS.clear()

    client = TestClient(app)

    # 1. Missing auth rejected
    r_unauth = client.get("/api/v1/admin/dashboard/summary")
    assert r_unauth.status_code in (401, 403)

    # 2. Forged admin headers rejected
    r_forged = client.get(
        "/api/v1/admin/dashboard/summary",
        headers={"X-Admin-Role": "SUPER_ADMIN", "X-Admin-Id": "forged"},
    )
    assert r_forged.status_code in (401, 403)

    # 3. Tampered bearer token rejected
    r_tampered = client.get(
        "/api/v1/admin/dashboard/summary",
        headers={"Authorization": "Bearer tampered.invalid.token"},
    )
    assert r_tampered.status_code in (401, 403)

    # 4. Valid login
    r_login = client.post(
        "/api/v1/auth/login",
        json={"username": "admin@nidhara.in", "password": "NidharaAdmin!2026"},
    )
    assert r_login.status_code == 200
    token = r_login.json()["access_token"]
    assert token

    # 5. Logout revokes session
    r_logout = client.post("/api/v1/auth/logout", headers={"Authorization": f"Bearer {token}"})
    assert r_logout.status_code == 200
    r_reuse = client.get("/api/v1/admin/dashboard/summary", headers={"Authorization": f"Bearer {token}"})
    assert r_reuse.status_code in (401, 403)

    # 6. Repeated failed logins trigger 429 rate limit
    for _ in range(auth_router._LOGIN_MAX_FAILURES):
        r_bad = client.post(
            "/api/v1/auth/login",
            json={"username": "ratelimit_test@nidhara.in", "password": "wrong"},
        )
        assert r_bad.status_code == 401
        assert r_bad.json()["detail"] == "Invalid credentials"

    r_limited = client.post(
        "/api/v1/auth/login",
        json={"username": "ratelimit_test@nidhara.in", "password": "wrong"},
    )
    assert r_limited.status_code == 429
    auth_router._FAILED_ATTEMPTS.clear()
