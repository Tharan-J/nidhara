"""Mechanism-agnostic request identity and business-level authorization hook."""

from dataclasses import dataclass
from fastapi import Header, HTTPException, status

from app.core.config import get_settings


@dataclass(frozen=True)
class RequestIdentity:
    """Authenticated caller identity and permitted business scopes."""

    subject_id: str
    allowed_business_ids: frozenset[str] | None = None
    is_admin: bool = False


def get_request_identity(
    x_nidhara_subject: str | None = Header(default=None),
    x_nidhara_business_ids: str | None = Header(default=None),
    x_nidhara_role: str | None = Header(default=None),
) -> RequestIdentity:
    """Resolve caller identity according to configured auth_mode.

    When auth_mode == 'disabled' (default local/dev parity), returns a permissive
    system identity. When auth_mode == 'gateway', requires upstream-injected
    identity headers.
    """
    settings = get_settings()
    if settings.auth_mode == "disabled":
        return RequestIdentity(subject_id="local-dev", allowed_business_ids=None, is_admin=True)

    if not x_nidhara_subject:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing authenticated subject header.",
        )

    is_admin = (x_nidhara_role or "").strip().lower() in {"admin", "internal"}
    allowed: frozenset[str] | None = None
    if not is_admin:
        raw_ids = [b.strip() for b in (x_nidhara_business_ids or "").split(",") if b.strip()]
        allowed = frozenset(raw_ids)

    return RequestIdentity(
        subject_id=x_nidhara_subject.strip(),
        allowed_business_ids=allowed,
        is_admin=is_admin,
    )


ORPHANED_LEGACY_BUSINESS_ID = "__ORPHANED_LEGACY__"


def authorize_business_access(business_id: str, identity: RequestIdentity) -> None:
    """Enforce business-level authorization for the given RequestIdentity."""
    if business_id == ORPHANED_LEGACY_BUSINESS_ID:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Quarantined orphaned legacy workflow cannot be accessed as a business.",
        )
    if identity.is_admin:
        return
    if identity.allowed_business_ids is None or business_id not in identity.allowed_business_ids:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Caller '{identity.subject_id}' is not authorized for business '{business_id}'.",
        )


def require_internal_or_admin(identity: RequestIdentity, *, action: str = "internal orchestration") -> None:
    """Restrict specialist agent write/orchestration routes to admin or internal callers."""
    if not identity.is_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Direct caller access to '{action}' is forbidden; use Intake Agent.",
        )
# ---------------------------------------------------------------------------
# Shared Bearer Session Authentication (Case Agent, Orchestrator, Admin UI)
# ---------------------------------------------------------------------------

import base64
import hashlib
import hmac
import json
import os
import time
import uuid
from typing import Any

from sqlalchemy import Boolean, Integer, String, create_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column

_SESSION_TTL_SECONDS = 3600 * 8
_MEM_SESSIONS: dict[str, dict[str, Any]] = {}


class _AuthBase(DeclarativeBase):
    pass


class AuthSessionORM(_AuthBase):
    __tablename__ = "auth_sessions"

    session_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str] = mapped_column(String(128), nullable=False)
    role: Mapped[str] = mapped_column(String(64), nullable=False)
    business_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    expires_at: Mapped[int] = mapped_column(Integer, nullable=False)
    revoked: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


def _get_signing_secret() -> bytes:
    secret = os.environ.get("NIDHARA_AUTH_SECRET", "")
    if not secret:
        secret = "ephemeral-unconfigured-secret"
    return secret.encode("utf-8")


def _hash_pw(pw: str) -> str:
    return hashlib.sha256(pw.encode("utf-8")).hexdigest()


def _configured_users() -> dict[str, dict[str, Any]]:
    users: dict[str, dict[str, Any]] = {}
    env_specs = [
        ("admin@nidhara.in", "admin_reviewer_1", "SCHEME_REVIEWER", None, "NIDHARA_ADMIN_PASSWORD"),
        ("superadmin@nidhara.in", "super_admin_1", "SUPER_ADMIN", None, "NIDHARA_SUPERADMIN_PASSWORD"),
        ("biz1@nidhara.in", "owner_biz_1", "BUSINESS_OWNER", "biz_1", "NIDHARA_BIZ1_PASSWORD"),
    ]
    for email, uid, role, bid, env_var in env_specs:
        pw = os.environ.get(env_var, "").strip()
        if pw:
            users[email] = {
                "user_id": uid,
                "password_hash": _hash_pw(pw),
                "role": role,
                "business_id": bid,
            }
    return users


def authenticate_user(username: str, password: str) -> dict[str, Any] | None:
    if not password:
        return None
    user = _configured_users().get(username.strip().lower())
    if not user:
        return None
    if not hmac.compare_digest(user["password_hash"], _hash_pw(password)):
        return None
    return {
        "user_id": user["user_id"],
        "role": user["role"],
        "business_id": user["business_id"],
    }


def _sign(payload_b64: str) -> str:
    sig = hmac.new(_get_signing_secret(), payload_b64.encode("utf-8"), hashlib.sha256).digest()
    return base64.urlsafe_b64encode(sig).decode("ascii").rstrip("=")


def create_session_token(user: dict[str, Any], ttl_seconds: int = _SESSION_TTL_SECONDS) -> tuple[str, dict[str, Any]]:
    now = int(time.time())
    session_id = f"sess_{uuid.uuid4().hex[:16]}"
    exp = now + ttl_seconds
    session_data = {
        "session_id": session_id,
        "user_id": user["user_id"],
        "role": user["role"],
        "business_id": user.get("business_id"),
        "exp": exp,
        "revoked": False,
    }
    settings = get_settings()
    if settings.database_url:
        engine = create_engine(settings.database_url)
        try:
            _AuthBase.metadata.create_all(engine)
            with Session(engine) as db:
                db.add(
                    AuthSessionORM(
                        session_id=session_id,
                        user_id=user["user_id"],
                        role=user["role"],
                        business_id=user.get("business_id"),
                        expires_at=exp,
                        revoked=False,
                    )
                )
                db.commit()
        finally:
            engine.dispose()
    else:
        _MEM_SESSIONS[session_id] = session_data

    payload_bytes = json.dumps(
        {
            "sid": session_id,
            "uid": user["user_id"],
            "role": user["role"],
            "bid": user.get("business_id"),
            "exp": exp,
        },
        separators=(",", ":"),
    ).encode("utf-8")
    payload_b64 = base64.urlsafe_b64encode(payload_bytes).decode("ascii").rstrip("=")
    token = f"{payload_b64}.{_sign(payload_b64)}"
    return token, session_data


def verify_session_token(token: str) -> dict[str, Any] | None:
    if not token or "." not in token:
        return None
    try:
        payload_b64, sig = token.split(".", 1)
        if not hmac.compare_digest(sig, _sign(payload_b64)):
            return None
        padded = payload_b64 + "=" * (-len(payload_b64) % 4)
        payload = json.loads(base64.urlsafe_b64decode(padded).decode("utf-8"))
        now = int(time.time())
        if payload.get("exp", 0) < now:
            return None
        sid = payload.get("sid")
        settings = get_settings()
        if settings.database_url:
            engine = create_engine(settings.database_url)
            try:
                _AuthBase.metadata.create_all(engine)
                with Session(engine) as db:
                    sess = db.get(AuthSessionORM, sid)
                    if not sess or sess.revoked or sess.expires_at < now:
                        return None
                    return {
                        "session_id": sid,
                        "user_id": sess.user_id,
                        "role": sess.role,
                        "business_id": sess.business_id,
                    }
            finally:
                engine.dispose()
        else:
            sess = _MEM_SESSIONS.get(sid)
            if not sess or sess.get("revoked") or sess.get("exp", 0) < now:
                return None
            return {
                "session_id": sid,
                "user_id": sess["user_id"],
                "role": sess["role"],
                "business_id": sess.get("business_id"),
            }
    except Exception:
        return None


def revoke_session(session_id: str) -> bool:
    settings = get_settings()
    if settings.database_url:
        engine = create_engine(settings.database_url)
        try:
            _AuthBase.metadata.create_all(engine)
            with Session(engine) as db:
                sess = db.get(AuthSessionORM, session_id)
                if not sess:
                    return False
                sess.revoked = True
                db.commit()
                return True
        finally:
            engine.dispose()
    sess = _MEM_SESSIONS.get(session_id)
    if not sess:
        return False
    sess["revoked"] = True
    return True
