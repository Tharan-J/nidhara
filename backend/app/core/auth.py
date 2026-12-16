import base64
import hashlib
import hmac
import json
import secrets
import time
from typing import Optional

from fastapi import Depends, Header, HTTPException
from app.core.config import settings

# Ephemeral fallback secret per process if ADMIN_AUTH_SECRET is not set in env
_PROCESS_SECRET = secrets.token_urlsafe(32)


def _signing_secret() -> bytes:
    raw = settings.ADMIN_AUTH_SECRET or _PROCESS_SECRET
    return raw.encode("utf-8")


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(s: str) -> bytes:
    pad = "=" * ((4 - len(s) % 4) % 4)
    return base64.urlsafe_b64decode(s + pad)


def verify_admin_credentials(email: str, password: str) -> bool:
    configured_email = (settings.ADMIN_LOGIN_EMAIL or "").strip().lower()
    configured_password = settings.ADMIN_PASSWORD or ""
    if not configured_email or not configured_password:
        return False
    email_ok = hmac.compare_digest(email.strip().lower(), configured_email)
    pw_ok = hmac.compare_digest(password, configured_password)
    return email_ok and pw_ok


def create_admin_token(*, email: str, name: str = "Nidhara Admin", role: str = "ADMIN") -> str:
    now = int(time.time())
    payload = {
        "sub": email.strip().lower(),
        "name": name,
        "role": role,
        "iat": now,
        "exp": now + settings.ADMIN_TOKEN_TTL_SECONDS,
    }
    payload_b64 = _b64url_encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    sig = hmac.new(_signing_secret(), payload_b64.encode("ascii"), hashlib.sha256).digest()
    return f"{payload_b64}.{_b64url_encode(sig)}"


def decode_admin_token(token: str) -> Optional[dict]:
    try:
        parts = token.split(".")
        if len(parts) != 2:
            return None
        payload_b64, sig_b64 = parts
        expected_sig = hmac.new(_signing_secret(), payload_b64.encode("ascii"), hashlib.sha256).digest()
        if not hmac.compare_digest(_b64url_encode(expected_sig), sig_b64):
            return None
        payload = json.loads(_b64url_decode(payload_b64))
        if int(payload.get("exp", 0)) < int(time.time()):
            return None
        return payload
    except Exception:
        return None


def require_admin(authorization: Optional[str] = Header(default=None)) -> dict:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Admin authentication required.")
    token = authorization.split(" ", 1)[1].strip()
    claims = decode_admin_token(token)
    if not claims:
        raise HTTPException(status_code=401, detail="Invalid or expired admin token.")
    return claims
