"""Shared authentication endpoints (/api/v1/auth)."""

from collections import defaultdict, deque
import time
from typing import Any
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from app.core.auth import authenticate_user, create_session_token, revoke_session
from app.core.logging import get_logger

router = APIRouter(prefix="/auth", tags=["Authentication"])
logger = get_logger(__name__)

_LOGIN_WINDOW_SECONDS = 60.0
_LOGIN_MAX_FAILURES = 10
_FAILED_ATTEMPTS: dict[str, deque[float]] = defaultdict(deque)


class LoginRequest(BaseModel):
    username: str
    password: str


def _prune_and_check_rate_limit(key: str) -> None:
    now = time.monotonic()
    q = _FAILED_ATTEMPTS[key]
    while q and now - q[0] > _LOGIN_WINDOW_SECONDS:
        q.popleft()
    if len(q) >= _LOGIN_MAX_FAILURES:
        logger.warning("auth_login_rate_limited", key=key)
        raise HTTPException(status_code=429, detail="Too many login attempts. Try again later.")


@router.post("/login")
def login(body: LoginRequest, request: Request) -> dict[str, Any]:
    client_ip = request.client.host if request.client else "unknown"
    rate_key = f"{client_ip}:{body.username.lower()}"
    _prune_and_check_rate_limit(rate_key)
    user = authenticate_user(body.username, body.password)
    if not user:
        _FAILED_ATTEMPTS[rate_key].append(time.monotonic())
        logger.warning("auth_login_failed", username=body.username, client_ip=client_ip)
        raise HTTPException(status_code=401, detail="Invalid credentials")
    _FAILED_ATTEMPTS.pop(rate_key, None)
    token, sess = create_session_token(user)
    logger.info("auth_login_success", user_id=user.get("user_id"), role=user.get("role"), client_ip=client_ip)
    return {
        "access_token": token,
        "token_type": "bearer",
        "expires_at": sess["exp"],
        "user": user,
    }


@router.post("/logout")
def logout(request: Request) -> dict[str, Any]:
    ctx = getattr(request.state, "auth_context", None)
    if not ctx or not ctx.get("session_id"):
        raise HTTPException(status_code=401, detail="Not authenticated")
    revoke_session(ctx["session_id"])
    logger.info("auth_logout_success", user_id=ctx.get("user_id"), role=ctx.get("role"))
    return {"status": "revoked"}


@router.get("/me")
def me(request: Request) -> dict[str, Any]:
    ctx = getattr(request.state, "auth_context", None)
    if not ctx:
        raise HTTPException(status_code=401, detail="Not authenticated")
    return {"user": ctx}
