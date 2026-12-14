"""Thin FastAPI routes for the Nidhara Case Agent (/api/v1/case)."""

from contextlib import contextmanager
from typing import Any, Iterator
from fastapi import APIRouter, Depends, HTTPException, Request
from langgraph.checkpoint.postgres import PostgresSaver
from pydantic import BaseModel, Field
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.llm.gemini_adapter import GeminiProviderAdapter
from app.llm.usage_tracker import LLMUsageTracker

router = APIRouter(prefix="/case", tags=["Case Agent"])


@contextmanager
def _db_session() -> Iterator[Session | None]:
    settings = get_settings()
    if not settings.database_url:
        yield None
        return
    engine = create_engine(settings.database_url)
    with Session(engine) as session:
        yield session
        session.commit()
    engine.dispose()


@contextmanager
def _managed_runtime() -> Iterator[Any]:
    try:
        from agents.case_agent.runtime import CaseAgentRuntime
    except ImportError as exc:
        raise HTTPException(
            status_code=503,
            detail="Case Agent runtime (agents.case_agent) is unavailable on this host.",
        ) from exc

    settings = get_settings()
    if settings.database_url:
        pg_dsn = settings.database_url.replace("postgresql+psycopg://", "postgresql://")
        engine = create_engine(settings.database_url)
        with PostgresSaver.from_conn_string(pg_dsn) as cp, Session(engine) as session:
            cp.setup()
            yield CaseAgentRuntime(
                persistence_mode="postgres",
                db_session=session,
                checkpointer=cp,
            )
            session.commit()
        engine.dispose()
    else:
        yield CaseAgentRuntime(persistence_mode="memory")


class ConversationalApiRequest(BaseModel):
    query: str
    business_id: str | None = None
    conversation_id: str | None = None
    preferred_language: str = "en"


class WhatIfApiRequest(BaseModel):
    scheme_id: str
    baseline_context: dict[str, Any] = Field(default_factory=dict)
    assumptions: dict[str, Any] = Field(default_factory=dict)


def _get_server_auth_context(request: Request) -> dict[str, Any] | None:
    """Return server-side authenticated context if injected; never trust client headers."""
    return getattr(request.state, "auth_context", None)


def require_admin_context(
    auth_context: dict[str, Any] | None = Depends(_get_server_auth_context),
) -> dict[str, Any]:
    if not auth_context or auth_context.get("role") not in {"SCHEME_REVIEWER", "SUPER_ADMIN"}:
        raise HTTPException(
            status_code=403,
            detail="Administrative access disabled without authenticated server-side admin context.",
        )
    return auth_context


def require_business_context(
    auth_context: dict[str, Any] | None = Depends(_get_server_auth_context),
) -> dict[str, Any]:
    if not auth_context:
        raise HTTPException(
            status_code=401,
            detail="Authenticated server-side context required.",
        )
    return auth_context


def _assert_business_ownership(auth_context: dict[str, Any], business_id: str | None) -> None:
    if auth_context.get("role") in {"SCHEME_REVIEWER", "SUPER_ADMIN"}:
        return
    if business_id and auth_context.get("business_id") != business_id:
        raise HTTPException(status_code=403, detail="Business ownership authorization failed.")


@router.get("/health")
def case_agent_health() -> dict[str, Any]:
    settings = get_settings()
    gemini_configured = bool(
        settings.gemini_api_key and settings.gemini_api_key != "your-gemini-api-key"
    )
    db_configured = bool(settings.database_url)
    return {
        "status": "ok",
        "agent": "CASE_AGENT",
        "persistence_mode": "postgres" if db_configured else "memory",
        "database_configured": db_configured,
        "gemini_configured": gemini_configured,
        "gemini_status": "CONFIGURED" if gemini_configured else "UNCONFIGURED",
    }


@router.post("/assess")
def assess_case(request: dict[str, Any]) -> dict[str, Any]:
    from agents.case_agent.schemas import CaseAgentRequest

    req = CaseAgentRequest(**request)
    with _managed_runtime() as rt:
        try:
            out = rt.run(req)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {
            "workflow_id": out["workflow_id"],
            "execution_id": out["execution_id"],
            "persistence_mode": rt.persistence_mode,
            "status": out["current_status"],
            "tool_results": out["tool_results"],
            "llm_call_count": out["llm_call_count"],
        }


@router.get("/workflows/{workflow_id}")
def get_workflow_state(
    workflow_id: str,
    auth_context: dict[str, Any] = Depends(require_business_context),
) -> dict[str, Any]:
    with _managed_runtime() as rt:
        snapshot = rt.graph.get_state({"configurable": {"thread_id": workflow_id}})
        if not snapshot or not snapshot.values:
            raise HTTPException(status_code=404, detail=f"Workflow {workflow_id} not found")
        vals = snapshot.values
        _assert_business_ownership(auth_context, vals.get("business_id"))
        return {
            "workflow_id": vals.get("workflow_id"),
            "execution_id": vals.get("execution_id"),
            "persistence_mode": rt.persistence_mode,
            "status": vals.get("current_status"),
            "tool_results": vals.get("tool_results", []),
        }


@router.get("/usage/{workflow_id}")
def get_workflow_usage(
    workflow_id: str,
    _auth: dict[str, Any] = Depends(require_business_context),
) -> dict[str, Any]:
    with _managed_runtime() as rt:
        if not rt.db_session:
            return {"workflow_id": workflow_id, "usage_source": "UNAVAILABLE"}
        tracker = LLMUsageTracker(rt.db_session)
        totals = tracker.get_workflow_totals(workflow_id, agent_name="CASE_AGENT")
        return {
            "workflow_id": workflow_id,
            "agent_name": "CASE_AGENT",
            "usage_source": "PROVIDER_REPORTED",
            **totals,
        }


@router.get("/admin/reviews")
def list_admin_reviews(
    _admin: dict[str, Any] = Depends(require_admin_context),
) -> dict[str, Any]:
    with _db_session() as db:
        if not db:
            return {"reviews": []}
        from sqlalchemy import select
        from app.db.case_agent_models import CaseAdminReviewORM

        rows = list(db.scalars(select(CaseAdminReviewORM)))
        return {
            "reviews": [
                {
                    "review_request_id": r.review_request_id,
                    "scheme_id": r.scheme_id,
                    "candidate_version_id": r.candidate_version_id,
                    "status": r.status,
                    "revision": r.revision,
                }
                for r in rows
            ]
        }


@router.get("/admin/reviews/{review_request_id}")
def get_admin_review(
    review_request_id: str,
    _admin: dict[str, Any] = Depends(require_admin_context),
) -> dict[str, Any]:
    with _db_session() as db:
        if not db:
            raise HTTPException(status_code=503, detail="Database not configured")
        from sqlalchemy import select
        from app.db.case_agent_models import CaseAdminReviewORM, CaseSchemeVersionORM

        rev = db.get(CaseAdminReviewORM, review_request_id)
        if not rev:
            raise HTTPException(status_code=404, detail=f"Review {review_request_id} not found")
        cand = db.scalar(
            select(CaseSchemeVersionORM).where(
                CaseSchemeVersionORM.scheme_id == rev.scheme_id,
                CaseSchemeVersionORM.version == rev.candidate_version_id,
            )
        )
        return {
            "review_request_id": rev.review_request_id,
            "scheme_id": rev.scheme_id,
            "candidate_version_id": rev.candidate_version_id,
            "status": rev.status,
            "revision": rev.revision,
            "candidate_publication_status": cand.publication_status if cand else None,
            "candidate_rules_count": len(cand.rules_json) if cand else 0,
        }


class AdminDecisionApiRequest(BaseModel):
    decision_type: str
    expected_revision: int
    reason: str
    idempotency_key: str


@router.post("/admin/reviews/{review_request_id}/decision")
def submit_admin_review_decision(
    review_request_id: str,
    body: AdminDecisionApiRequest,
    admin_context: dict[str, Any] = Depends(require_admin_context),
) -> dict[str, Any]:
    admin_id = admin_context.get("user_id") or admin_context.get("admin_id") or "system_admin"
    admin_role = admin_context["role"]
    if not body.reason.strip():
        raise HTTPException(status_code=400, detail="Decision reason is required.")

    with _db_session() as db:
        if not db:
            raise HTTPException(status_code=503, detail="Database not configured")
        from app.db.case_agent_models import CaseAdminReviewORM

        rev = db.get(CaseAdminReviewORM, review_request_id)
        if not rev:
            raise HTTPException(status_code=404, detail=f"Review {review_request_id} not found")
        for entry in rev.decision_history_json or []:
            if entry.get("idempotency_key") == body.idempotency_key:
                return {
                    "review_request_id": rev.review_request_id,
                    "previous_status": entry.get("previous_status"),
                    "status": rev.status,
                    "revision": rev.revision,
                    "idempotent_replay": True,
                }
        if rev.revision != body.expected_revision:
            raise HTTPException(status_code=409, detail="Stale review revision")

        status_map = {
            "APPROVE": "APPROVED",
            "REJECT": "REJECTED",
            "REQUEST_FURTHER_INVESTIGATION": "INVESTIGATION_REQUESTED",
            "REQUEST_CORRECTION": "CORRECTION_REQUESTED",
            "MARK_UNCONFIRMED": "UNCONFIRMED",
            "DEFER": "DEFERRED",
        }
        if body.decision_type not in status_map:
            raise HTTPException(status_code=400, detail=f"Invalid decision_type: {body.decision_type}")

        prev_status = rev.status
        rev.status = status_map[body.decision_type]
        rev.revision += 1
        rev.decision_history_json = [
            *(rev.decision_history_json or []),
            {
                "admin_id": admin_id,
                "role": admin_role,
                "decision_type": body.decision_type,
                "reason": body.reason,
                "idempotency_key": body.idempotency_key,
                "previous_status": prev_status,
                "new_status": rev.status,
            },
        ]
        db.flush()
        return {
            "review_request_id": rev.review_request_id,
            "previous_status": prev_status,
            "status": rev.status,
            "revision": rev.revision,
        }


@router.get("/alerts/{business_id}")
def list_business_alerts(
    business_id: str,
    auth_context: dict[str, Any] = Depends(require_business_context),
) -> dict[str, Any]:
    _assert_business_ownership(auth_context, business_id)
    with _managed_runtime() as rt:
        if not rt.db_session:
            return {"alerts": []}
        from sqlalchemy import select
        from app.db.case_agent_models import CaseUserAlertORM

        rows = list(
            rt.db_session.scalars(
                select(CaseUserAlertORM).where(CaseUserAlertORM.business_id == business_id)
            )
        )
        return {
            "alerts": [
                {
                    "alert_id": a.alert_id,
                    "scheme_id": a.scheme_id,
                    "scheme_version": a.scheme_version,
                    "title": a.title,
                    "delivery_status": a.delivery_status,
                    "read": a.read,
                }
                for a in rows
            ]
        }


@router.post("/conversational")
def conversational_turn(
    body: ConversationalApiRequest,
    auth_context: dict[str, Any] = Depends(require_business_context),
) -> dict[str, Any]:
    _assert_business_ownership(auth_context, body.business_id)
    settings = get_settings()
    gemini_configured = bool(
        settings.gemini_api_key and settings.gemini_api_key != "your-gemini-api-key"
    )
    with _managed_runtime() as rt:
        llm_adapter = GeminiProviderAdapter() if gemini_configured else None
        usage_tracker = LLMUsageTracker(rt.db_session) if rt.db_session else None
        req = CaseAgentRequest(
            request_id="api_conv",
            task_type=TaskType.CREDIT_READINESS_ASSESSMENT,
            query=body.query,
        )
        return rt.run_conversational(
            req,
            llm_adapter=llm_adapter,
            usage_tracker=usage_tracker,
            conversation_id=body.conversation_id,
        )


@router.get("/schemes")
def list_schemes() -> dict[str, Any]:
    with _db_session() as db:
        if not db:
            return {"schemes": []}
        from sqlalchemy import select
        from app.db.case_agent_models import CaseSchemeVersionORM

        rows = list(
            db.scalars(
                select(CaseSchemeVersionORM).where(
                    CaseSchemeVersionORM.publication_status == "PUBLISHED",
                    CaseSchemeVersionORM.is_test_fixture == False,  # noqa: E712
                )
            )
        )
        return {
            "schemes": [
                {
                    "scheme_id": r.scheme_id,
                    "official_name": r.official_name,
                    "version": r.version,
                    "publication_status": r.publication_status,
                }
                for r in rows
            ]
        }


@router.post("/what-if")
def run_what_if(body: WhatIfApiRequest) -> dict[str, Any]:
    with _managed_runtime() as rt:
        try:
            return rt.registry.execute(
                tool_name="simulate_what_if_assessment",
                arguments=body.model_dump(),
                allowed_tools=("simulate_what_if_assessment",),
                current_tool_calls=0,
                max_tool_calls=5,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
