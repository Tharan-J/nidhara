import logging
from typing import Any, Optional
from langgraph.types import Command

from app.core.observability import (
    current_conversation_id_var,
    current_turn_id_var,
    current_workflow_id_var,
    record_workflow_end,
    record_workflow_start,
)
from app.db.session import SessionLocal
from app.schemas.state import (
    ClarificationRequirement,
    OrchestratorFindings,
    OrchestratorRequest,
)
from app.services.graph_store import load_graph_view

logger = logging.getLogger(__name__)


def _build_raw_input_from_request(req: OrchestratorRequest) -> dict[str, Any]:
    ctx = dict(req.collected_context or {})
    candidates = req.evidence_candidates or []
    latest_cand = candidates[-1] if candidates else {}
    claim = latest_cand.get("claim") or ctx.get("active_claim") or {}

    parts: list[str] = []
    if claim.get("item"):
        parts.append(str(claim["item"]))
    if claim.get("counterparty"):
        parts.append(f"party: {claim['counterparty']}")
    if claim.get("amount") is not None:
        parts.append(f"amount: ₹{claim['amount']}")
    if claim.get("date_text"):
        parts.append(f"date: {claim['date_text']}")
    if claim.get("payment_status"):
        parts.append(f"payment: {claim['payment_status']}")
    if claim.get("due_date_text"):
        parts.append(f"due: {claim['due_date_text']}")

    synthesized_text = latest_cand.get("text") or latest_cand.get("transcript") or ", ".join(parts)
    active_claim = ctx.get("active_claim") or {}
    is_credit_tx = active_claim.get("payment_status") in ("credit_receivable", "credit_payable")

    raw_input: dict[str, Any] = {
        "source_type": latest_cand.get("source_type") or ("invoice_photo" if req.has_media else "manual_text"),
        "text": synthesized_text,
        "transcript": latest_cand.get("transcript"),
        "media_url": latest_cand.get("media_url"),
        "image_base64": latest_cand.get("image_base64"),
        "mime_type": latest_cand.get("mime_type"),
        "stated_purpose": claim.get("stated_purpose") or ctx.get("stated_purpose"),
        "requested_amount": claim.get("requested_amount") or ctx.get("requested_amount"),
        "is_credit_tx": is_credit_tx,
        "bi_period": ctx.get("bi_period"),
        "bi_start_date": ctx.get("bi_start_date"),
        "bi_end_date": ctx.get("bi_end_date"),
        "bi_tier": ctx.get("bi_tier"),
    }
    if req.clarification_answer:
        raw_input["clarification_answer"] = req.clarification_answer
    return raw_input


def _intent_to_workflow_type(req: OrchestratorRequest) -> str:
    if req.intent in ("business_intelligence", "status_check"):
        return "business_intelligence"
    if req.intent in ("loan_inquiry", "dossier_request"):
        return "loan_assessment"
    if req.intent == "receivables_inquiry":
        return "receivables_analysis"
    if req.intent == "clarification_reply":
        return "clarification_resume"
    return "transaction_ingest"


def run_langgraph_workflow(
    *,
    workflow_id: str,
    workflow_type: str,
    user_id: str,
    raw_input: Optional[dict[str, Any]] = None,
    batch_items: Optional[list[dict[str, Any]]] = None,
    conversation_id: Optional[str] = None,
    turn_id: Optional[str] = None,
    explicit_dossier_request: bool = False,
    bi_query: Optional[str] = None,
    resume_payload: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    """
    Single unified LangGraph Orchestrator entry point for all 4 workflows:
    - collection_processing
    - business_intelligence
    - loan_assessment
    - clarification_resume (plus transaction_ingest / receivables_analysis)
    """
    conv_tok = current_conversation_id_var.set(conversation_id)
    turn_tok = current_turn_id_var.set(turn_id)
    wf_tok = current_workflow_id_var.set(workflow_id)

    record_workflow_start(
        workflow_id=workflow_id,
        business_id=user_id,
        workflow_type=workflow_type,
        current_stage="orchestrator",
        conversation_id=conversation_id,
        turn_id=turn_id,
    )

    from app.agents.graph import build_orchestrator_graph

    graph = build_orchestrator_graph(with_checkpointer=True)
    config = {"configurable": {"thread_id": workflow_id}}

    try:
        if resume_payload is not None:
            result = graph.invoke(Command(resume=resume_payload), config=config)
        else:
            initial_state: dict[str, Any] = {
                "session_id": workflow_id,
                "workflow_id": workflow_id,
                "workflow_type": workflow_type,
                "conversation_id": conversation_id,
                "turn_id": turn_id,
                "user_id": user_id,
                "raw_input": raw_input or {},
                "batch_items": batch_items or [],
                "pending_clarifications": [],
                "completed_nodes": [],
                "current_node": None,
                "error_state": None,
                "retry_count": 0,
                "explicit_dossier_request": explicit_dossier_request,
                "bi_query": bi_query,
                "bi_result": None,
                "receivables_result": None,
                "purpose_classification": None,
                "prudence_decision": None,
                "prudence_details": None,
                "eligibility_result": None,
                "dossier_draft": None,
                "intake_response": None,
                "last_created_node_id": None,
                "created_node_ids": [],
                "agent_trace": [],
            }
            result = graph.invoke(initial_state, config=config)
    except Exception as exc:
        record_workflow_end(
            workflow_id=workflow_id,
            status="FAILED",
            error_message=f"{type(exc).__name__}: {exc}",
        )
        raise
    finally:
        current_conversation_id_var.reset(conv_tok)
        current_turn_id_var.reset(turn_tok)
        current_workflow_id_var.reset(wf_tok)

    interrupts = result.get("__interrupt__")
    if not interrupts:
        try:
            snap = graph.get_state(config)
            task_interrupts = []
            for t in getattr(snap, "tasks", ()) or ():
                if getattr(t, "interrupts", None):
                    task_interrupts.extend(t.interrupts)
            interrupts = task_interrupts or None
        except Exception:
            interrupts = None
    if interrupts:
        payload = interrupts[0].value if hasattr(interrupts[0], "value") else interrupts[0]
        record_workflow_end(
            workflow_id=workflow_id,
            status="AWAITING_REVIEW",
            current_stage="readiness_coach",
            active_agent="intake",
        )
        return {
            "status": "clarification_required",
            "workflow_id": workflow_id,
            "clarification": payload,
            "result": result,
        }

    record_workflow_end(
        workflow_id=workflow_id,
        status="COMPLETED",
        current_stage=result.get("current_node") or "completed",
        active_agent=None,
    )
    return {
        "status": "completed",
        "workflow_id": workflow_id,
        "result": result,
    }


def run_conversational_orchestrator(req: OrchestratorRequest) -> OrchestratorFindings:
    """
    Conversational adapter that delegates to the unified LangGraph Orchestrator
    and returns structured OrchestratorFindings to the Intake Agent.
    """
    wf_type = _intent_to_workflow_type(req)
    ctx = dict(req.collected_context or {})
    paused_wf_id = ctx.get("paused_workflow_id")

    # If resuming a paused workflow via conversation, reuse its original workflow_id!
    if wf_type == "clarification_resume" and paused_wf_id and req.clarification_answer:
        out = run_langgraph_workflow(
            workflow_id=paused_wf_id,
            workflow_type="clarification_resume",
            user_id=req.user_id,
            conversation_id=req.conversation_id,
            turn_id=req.turn_id,
            resume_payload=req.clarification_answer,
        )
    else:
        raw_input = _build_raw_input_from_request(req)
        out = run_langgraph_workflow(
            workflow_id=req.workflow_id,
            workflow_type=wf_type,
            user_id=req.user_id,
            raw_input=raw_input,
            conversation_id=req.conversation_id,
            turn_id=req.turn_id,
            explicit_dossier_request=(req.intent == "dossier_request"),
            bi_query=ctx.get("bi_query") or raw_input.get("text"),
        )

    res = out.get("result") or {}
    agents_executed = list(res.get("completed_nodes") or [])
    evidence_node_ids = list(res.get("created_node_ids") or [])
    if not evidence_node_ids and res.get("last_created_node_id"):
        evidence_node_ids = [res["last_created_node_id"]]

    clar_reqs: list[ClarificationRequirement] = []
    if out["status"] == "clarification_required":
        clar_payload = out.get("clarification") or {}
        for q in clar_payload.get("questions") or []:
            clar_reqs.append(
                ClarificationRequirement(
                    exchange_id=q.get("exchange_id"),
                    raised_by=q.get("raised_by", "readiness_coach"),
                    question=q.get("question", ""),
                    related_node_id=q.get("related_node_id"),
                )
            )

    lsp_summary = None
    if res.get("purpose_classification") or res.get("prudence_decision"):
        lsp_summary = {
            "purpose_classification": res.get("purpose_classification"),
            "prudence_decision": res.get("prudence_decision"),
            "prudence_details": res.get("prudence_details"),
            "eligibility_result": res.get("eligibility_result"),
            "dossier_draft": res.get("dossier_draft"),
        }

    evidence_summary = None
    if res.get("bi_result"):
        evidence_summary = res["bi_result"]
    elif evidence_node_ids:
        db = SessionLocal()
        try:
            view = load_graph_view(user_id=req.user_id, db=db)
            evidence_summary = {
                "tier_breakdown": view.tier_breakdown(),
                "last_created_node_id": res.get("last_created_node_id"),
            }
        finally:
            db.close()

    return OrchestratorFindings(
        workflow_id=out["workflow_id"],
        status="clarification_required" if clar_reqs else "completed",
        agents_executed=agents_executed,
        evidence_node_ids=evidence_node_ids,
        evidence_summary=evidence_summary,
        clarification_requirements=clar_reqs,
        receivables_flagged=list(res.get("receivables_result") or []),
        lsp_summary=lsp_summary,
        errors=[],
    )
