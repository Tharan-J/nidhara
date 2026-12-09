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
