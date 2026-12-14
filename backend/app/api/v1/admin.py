"""Unified Admin Dashboard API endpoints (/api/v1/admin/*)."""

from __future__ import annotations

from typing import Any
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings


def require_admin_context(request: Request) -> dict[str, Any]:
    ctx = getattr(request.state, "auth_context", None)
    if not ctx or ctx.get("role") not in {"SCHEME_REVIEWER", "SUPER_ADMIN"}:
        raise HTTPException(
            status_code=403,
            detail="Administrative access disabled without authenticated server-side admin context.",
        )
    return ctx
from app.db.case_agent_models import CaseAdminReviewORM, CaseSchemeVersionORM
from app.db.global_workflow_models import GlobalWorkflowORM
from app.db.models import (
    AuditEventRecord,
    ClarificationRequestRecord,
    DossierVersionRecord,
    EvidenceRunRecord,
    IntakePackageRecord,
    IntakeSessionRecord,
    LLMUsageRecord,
    VerificationRunRecord,
)

router = APIRouter(prefix="/admin", tags=["Admin Dashboard"])


def _get_db_session() -> Session:
    settings = get_settings()
    if not settings.database_url:
        raise HTTPException(status_code=503, detail="Database not configured")
    engine = create_engine(settings.database_url)
    return Session(engine)


@router.get("/dashboard/summary")
def get_dashboard_summary(_admin: dict[str, Any] = Depends(require_admin_context)) -> dict[str, Any]:
    with _get_db_session() as db:
        total_msmes = db.scalar(select(func.count(func.distinct(IntakePackageRecord.business_id)))) or 0
        verified_profiles = db.scalar(select(func.count(func.distinct(DossierVersionRecord.business_id)))) or 0
        scheme_eligible = db.scalar(select(func.count()).select_from(CaseSchemeVersionORM).where(CaseSchemeVersionORM.publication_status == "PUBLISHED")) or 0
        pending_reviews = db.scalar(select(func.count()).select_from(CaseAdminReviewORM).where(CaseAdminReviewORM.status == "PENDING_REVIEW")) or 0
        return {
            "total_msmes": total_msmes,
            "verified_profiles": verified_profiles,
            "scheme_eligible": scheme_eligible,
            "pending_reviews": pending_reviews,
        }


@router.get("/dashboard/business-journey")
def get_business_journey(_admin: dict[str, Any] = Depends(require_admin_context)) -> dict[str, Any]:
    with _get_db_session() as db:
        registered = db.scalar(select(func.count(func.distinct(IntakePackageRecord.business_id)))) or 0
        evidence_collected = db.scalar(select(func.count(func.distinct(EvidenceRunRecord.business_id)))) or 0
        verified = db.scalar(select(func.count(func.distinct(VerificationRunRecord.business_id)))) or 0
        assessed = db.scalar(select(func.count(func.distinct(DossierVersionRecord.business_id)))) or 0
        return {
            "stages": [
                {"stage": "Registered", "count": registered},
                {"stage": "Evidence collected", "count": evidence_collected},
                {"stage": "Verified", "count": verified},
                {"stage": "Assessed", "count": assessed},
                {"stage": "Application ready", "count": assessed},
            ]
        }


@router.get("/dashboard/pending-actions")
def get_pending_actions(_admin: dict[str, Any] = Depends(require_admin_context)) -> dict[str, Any]:
    with _get_db_session() as db:
        evidence_review = db.scalar(select(func.count()).select_from(ClarificationRequestRecord).where(ClarificationRequestRecord.status == "PENDING")) or 0
        scheme_updates = db.scalar(select(func.count()).select_from(CaseAdminReviewORM).where(CaseAdminReviewORM.status == "PENDING_REVIEW")) or 0
        failed_executions = db.scalar(select(func.count()).select_from(GlobalWorkflowORM).where(GlobalWorkflowORM.status == "FAILED")) or 0
        return {
            "evidence_review": evidence_review,
            "scheme_updates": scheme_updates,
            "failed_executions": failed_executions,
        }


@router.get("/businesses")
def list_businesses(
    search: str | None = None,
    _admin: dict[str, Any] = Depends(require_admin_context),
) -> dict[str, Any]:
    with _get_db_session() as db:
        stmt = select(IntakePackageRecord).order_by(IntakePackageRecord.id.desc()).limit(100)
        rows = list(db.scalars(stmt))
        items = []
        seen: set[str] = set()
        for r in rows:
            if r.business_id in seen:
                continue
            if search and search.lower() not in (r.business_id or "").lower():
                continue
            seen.add(r.business_id)
            items.append(
                {
                    "business_id": r.business_id,
                    "workflow_id": r.workflow_id,
                    "status": "ONBOARDED",
                    "created_at": r.created_at.isoformat() if getattr(r, "created_at", None) else None,
                }
            )
        return {"businesses": items}


@router.get("/businesses/{business_id}")
def get_business_profile(
    business_id: str,
    _admin: dict[str, Any] = Depends(require_admin_context),
) -> dict[str, Any]:
    with _get_db_session() as db:
        pkg = db.scalar(
            select(IntakePackageRecord)
            .where(IntakePackageRecord.business_id == business_id)
            .order_by(IntakePackageRecord.id.desc())
        )
        session = db.scalar(
            select(IntakeSessionRecord)
            .where(IntakeSessionRecord.business_id == business_id)
            .order_by(IntakeSessionRecord.id.desc())
        )
        if not pkg and not session:
            raise HTTPException(status_code=404, detail="Business not found")

        wf = db.scalar(
            select(GlobalWorkflowORM)
            .where(GlobalWorkflowORM.business_id == business_id)
            .order_by(GlobalWorkflowORM.updated_at.desc())
        )
        ev_runs = list(
            db.scalars(
                select(EvidenceRunRecord)
                .where(EvidenceRunRecord.business_id == business_id)
                .order_by(EvidenceRunRecord.id.desc())
                .limit(10)
            )
        )
        ver_runs = list(
            db.scalars(
                select(VerificationRunRecord)
                .where(VerificationRunRecord.business_id == business_id)
                .order_by(VerificationRunRecord.id.desc())
                .limit(10)
            )
        )
        raw_collected = (
            getattr(session, "collected_data_json", None)
            or getattr(session, "collected_data", None)
            or getattr(session, "payload", None)
            or {}
        )
        collected = raw_collected if isinstance(raw_collected, dict) else {}
        return {
            "business_id": business_id,
            "business_name": collected.get("business_name") or collected.get("enterprise_name"),
            "owner_name": collected.get("owner_name"),
            "sector": collected.get("sector") or collected.get("business_type"),
            "location": collected.get("location") or collected.get("city"),
            "preferred_language": getattr(session, "language", None),
            "workflow_id": getattr(wf, "global_workflow_id", None) or (pkg.workflow_id if pkg else None),
            "stage": getattr(wf, "current_stage", None),
            "status": getattr(wf, "status", None) or ("ONBOARDED" if pkg else "INTAKE"),
            "created_at": (
                pkg.created_at.isoformat()
                if pkg and getattr(pkg, "created_at", None)
                else (session.created_at.isoformat() if session and getattr(session, "created_at", None) else None)
            ),
            "collected_data": collected,
            "evidence_runs": [
                {
                    "workflow_id": e.workflow_id,
                    "status": e.status,
                    "created_at": e.created_at.isoformat() if getattr(e, "created_at", None) else None,
                }
                for e in ev_runs
            ],
            "verification_runs": [
                {
                    "verification_id": v.verification_id,
                    "status": v.status,
                    "created_at": v.created_at.isoformat() if getattr(v, "created_at", None) else None,
                }
                for v in ver_runs
            ],
        }


@router.get("/llm-usage")
def get_llm_usage(_admin: dict[str, Any] = Depends(require_admin_context)) -> dict[str, Any]:
    with _get_db_session() as db:
        rows = db.execute(
            select(
                LLMUsageRecord.id,
                LLMUsageRecord.agent_name,
                LLMUsageRecord.workflow_id,
                LLMUsageRecord.model,
                LLMUsageRecord.prompt_tokens,
                LLMUsageRecord.completion_tokens,
                LLMUsageRecord.total_tokens,
                LLMUsageRecord.created_at,
            )
            .order_by(LLMUsageRecord.id.desc())
            .limit(100)
        ).all()
        total_input = sum(r.prompt_tokens or 0 for r in rows)
        total_output = sum(r.completion_tokens or 0 for r in rows)
        total_tokens = sum(r.total_tokens or 0 for r in rows)
        return {
            "total_invocations": len(rows),
            "total_input_tokens": total_input,
            "total_output_tokens": total_output,
            "total_tokens": total_tokens,
            "records": [
                {
                    "id": r.id,
                    "agent_name": r.agent_name,
                    "workflow_id": r.workflow_id,
                    "model_name": r.model,
                    "prompt_tokens": r.prompt_tokens,
                    "completion_tokens": r.completion_tokens,
                    "total_tokens": r.total_tokens,
                    "created_at": r.created_at.isoformat() if r.created_at else None,
                }
                for r in rows
            ],
        }


@router.get("/audit-logs")
def get_audit_logs(_admin: dict[str, Any] = Depends(require_admin_context)) -> dict[str, Any]:
    with _get_db_session() as db:
        rows = list(db.scalars(select(AuditEventRecord).order_by(AuditEventRecord.id.desc()).limit(100)))
        return {
            "logs": [
                {
                    "event_id": r.event_id,
                    "workflow_id": r.workflow_id,
                    "business_id": r.business_id,
                    "event_type": r.event_type,
                    "actor_agent": r.actor_agent,
                    "summary": r.summary,
                    "created_at": r.created_at.isoformat() if r.created_at else None,
                }
                for r in rows
            ]
        }


@router.get("/system/health")
def get_system_health(_admin: dict[str, Any] = Depends(require_admin_context)) -> dict[str, Any]:
    settings = get_settings()
    gemini_ok = any(
        bool(k and not k.startswith("your-gemini-"))
        for k in (
            settings.gemini_api_key,
            settings.gemini_api_key_general,
            settings.gemini_api_key_verification,
        )
    )
    neo4j_ok = bool(settings.neo4j_uri and settings.neo4j_user and settings.neo4j_password)
    return {
        "status": "ok",
        "database_configured": bool(settings.database_url),
        "gemini_configured": gemini_ok,
        "neo4j_configured": neo4j_ok,
    }


@router.get("/agents/executions")
def get_agent_executions(_admin: dict[str, Any] = Depends(require_admin_context)) -> dict[str, Any]:
    with _get_db_session() as db:
        ev_rows = list(db.scalars(select(EvidenceRunRecord).order_by(EvidenceRunRecord.id.desc()).limit(25)))
        ver_rows = list(db.scalars(select(VerificationRunRecord).order_by(VerificationRunRecord.id.desc()).limit(25)))
        executions = [
            {
                "execution_id": r.workflow_id,
                "agent_name": "EVIDENCE_AGENT",
                "business_id": r.business_id,
                "status": r.status,
                "created_at": r.created_at.isoformat() if getattr(r, "created_at", None) else None,
            }
            for r in ev_rows
        ] + [
            {
                "execution_id": r.verification_id,
                "agent_name": "VERIFICATION_AGENT",
                "business_id": r.business_id,
                "status": r.status,
                "created_at": r.created_at.isoformat() if getattr(r, "created_at", None) else None,
            }
            for r in ver_rows
        ]
        return {"executions": executions}


@router.get("/verification/queue")
def get_verification_queue(_admin: dict[str, Any] = Depends(require_admin_context)) -> dict[str, Any]:
    with _get_db_session() as db:
        rows = db.execute(
            select(
                ClarificationRequestRecord.clarification_id,
                ClarificationRequestRecord.workflow_id,
                ClarificationRequestRecord.business_id,
                ClarificationRequestRecord.status,
                ClarificationRequestRecord.question_for_business_owner,
            )
            .where(ClarificationRequestRecord.status == "PENDING")
            .order_by(ClarificationRequestRecord.id.desc())
            .limit(50)
        ).all()
        return {
            "queue": [
                {
                    "clarification_id": r.clarification_id,
                    "workflow_id": r.workflow_id,
                    "business_id": r.business_id,
                    "status": r.status,
                    "question": r.question_for_business_owner,
                }
                for r in rows
            ]
        }


@router.get("/business/analytics")
def get_business_analytics(_admin: dict[str, Any] = Depends(require_admin_context)) -> dict[str, Any]:
    with _get_db_session() as db:
        total_businesses = db.scalar(select(func.count(func.distinct(IntakePackageRecord.business_id)))) or 0
        evidence_runs = db.scalar(select(func.count()).select_from(EvidenceRunRecord)) or 0
        dossiers = db.scalar(select(func.count()).select_from(DossierVersionRecord)) or 0
        return {
            "total_businesses": total_businesses,
            "evidence_runs": evidence_runs,
            "dossiers_generated": dossiers,
        }


@router.get("/operations/summary")
def get_operations_summary(_admin: dict[str, Any] = Depends(require_admin_context)) -> dict[str, Any]:
    with _get_db_session() as db:
        ev_count = db.scalar(select(func.count()).select_from(EvidenceRunRecord)) or 0
        ver_count = db.scalar(select(func.count()).select_from(VerificationRunRecord)) or 0
        gwf_count = db.scalar(select(func.count()).select_from(GlobalWorkflowORM)) or 0
        return {
            "evidence_runs": ev_count,
            "verification_runs": ver_count,
            "global_workflows": gwf_count,
        }


@router.get("/evidence/summary")
def get_evidence_summary(_admin: dict[str, Any] = Depends(require_admin_context)) -> dict[str, Any]:
    with _get_db_session() as db:
        runs = db.execute(
            select(EvidenceRunRecord.workflow_id, EvidenceRunRecord.business_id, EvidenceRunRecord.status)
            .order_by(EvidenceRunRecord.id.desc())
            .limit(25)
        ).all()
        return {
            "total_runs": len(runs),
            "runs": [
                {"workflow_id": r.workflow_id, "business_id": r.business_id, "status": r.status}
                for r in runs
            ],
        }


@router.get("/businesses/{business_id}/graph")
def get_business_graph(
    business_id: str,
    graph_version: str | None = None,
    _admin: dict[str, Any] = Depends(require_admin_context),
) -> dict[str, Any]:
    from app.graph.client import Neo4jClient
    from app.graph.read_only import ReadOnlyEvidenceGraphReader

    resolved_version = graph_version or "v1"

    client = Neo4jClient()
    try:
        reader = ReadOnlyEvidenceGraphReader(client)
        nodes_page = reader.list_nodes_paginated(
            business_id=business_id,
            graph_version=resolved_version,
            limit=100,
        )
        rels_page = reader.list_relationships_paginated(
            business_id=business_id,
            graph_version=resolved_version,
            limit=100,
        )
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Neo4j graph service unavailable: {exc}") from exc
    finally:
        client.close()

    nodes = [
        {
            "id": n.get("node_id") or n.get("id"),
            "type": n.get("node_type") or "evidence",
            "label": n.get("label") or n.get("node_id") or "Node",
            "metadata": n,
        }
        for n in nodes_page.get("items", [])
    ]
    edges = [
        {
            "id": r.get("relationship_id") or f"e_{r.get('source_node_id')}_{r.get('target_node_id')}",
            "source": r.get("source_node_id"),
            "target": r.get("target_node_id"),
            "type": r.get("relationship_type") or "RELATED_TO",
        }
        for r in rels_page.get("items", [])
    ]
    return {
        "business_id": business_id,
        "graph_version": resolved_version,
        "nodes": nodes,
        "edges": edges,
    }


@router.get("/verification/console")
def get_verification_console(_admin: dict[str, Any] = Depends(require_admin_context)) -> dict[str, Any]:
    with _get_db_session() as db:
        runs = db.execute(
            select(VerificationRunRecord.verification_id, VerificationRunRecord.business_id, VerificationRunRecord.status)
            .order_by(VerificationRunRecord.id.desc())
            .limit(25)
        ).all()
        return {
            "runs": [
                {"verification_id": r.verification_id, "business_id": r.business_id, "status": r.status}
                for r in runs
            ]
        }


@router.get("/agents/status")
def get_agents_status(_admin: dict[str, Any] = Depends(require_admin_context)) -> dict[str, Any]:
    with _get_db_session() as db:
        intake_count = db.scalar(select(func.count()).select_from(IntakePackageRecord)) or 0
        ev_count = db.scalar(select(func.count()).select_from(EvidenceRunRecord)) or 0
        ver_count = db.scalar(select(func.count()).select_from(VerificationRunRecord)) or 0
        return {
            "agents": [
                {"name": "Intake Voice Agent", "status": "READY" if intake_count >= 0 else "UNAVAILABLE", "executions": intake_count},
                {"name": "Evidence Intelligence Agent", "status": "READY", "executions": ev_count},
                {"name": "Verification Agent", "status": "READY", "executions": ver_count},
                {"name": "Case Agent", "status": "BLOCKED", "executions": 0},
            ]
        }


@router.get("/voice-sessions")
def get_voice_sessions(_admin: dict[str, Any] = Depends(require_admin_context)) -> dict[str, Any]:
    with _get_db_session() as db:
        rows = db.execute(
            select(IntakePackageRecord.package_id, IntakePackageRecord.business_id, IntakePackageRecord.workflow_id)
            .order_by(IntakePackageRecord.id.desc())
            .limit(25)
        ).all()
        return {
            "sessions": [
                {"session_id": r.package_id, "business_id": r.business_id, "workflow_id": r.workflow_id}
                for r in rows
            ]
        }


@router.get("/roles")
def get_roles(_admin: dict[str, Any] = Depends(require_admin_context)) -> dict[str, Any]:
    return {
        "roles": [
            {"role": "SUPER_ADMIN", "permissions": ["ALL_ADMIN_READ", "ALL_ADMIN_WRITE", "SCHEME_PUBLISH"]},
            {"role": "SCHEME_REVIEWER", "permissions": ["ADMIN_READ", "SCHEME_REVIEW"]},
            {"role": "BUSINESS_OWNER", "permissions": ["OWN_BUSINESS_READ", "CLARIFICATION_RESPOND"]},
        ]
    }


@router.get("/models")
def get_models(_admin: dict[str, Any] = Depends(require_admin_context)) -> dict[str, Any]:
    settings = get_settings()
    return {
        "models": [
            {
                "provider": "google_genai",
                "model": settings.gemini_model,
                "configured": bool(settings.gemini_api_key and settings.gemini_api_key != "your-gemini-api-key"),
            }
        ]
    }


@router.get("/budgets")
def get_budgets(_admin: dict[str, Any] = Depends(require_admin_context)) -> dict[str, Any]:
    from app.orchestrator.resource_manager import ResourceLimits

    limits = ResourceLimits()
    return {
        "max_rework_cycles": limits.max_rework_cycles,
        "max_agent_executions": limits.max_agent_executions,
        "max_llm_calls_per_execution": limits.max_llm_calls_per_execution,
        "max_tokens_per_workflow": limits.max_tokens_per_workflow,
        "max_transient_retries": limits.max_transient_retries,
    }
