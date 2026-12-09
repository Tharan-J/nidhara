"""Main LangGraph coordinator for Nidhara Verification Agent."""

from concurrent.futures import ThreadPoolExecutor, as_completed
import time
from typing import Any, Callable
from langgraph.graph import END, StateGraph
from sqlalchemy import select
from sqlalchemy.orm import Session

from agents.verification.invalidation import (
    can_release_qualified_snapshot,
    select_affected_thread_ids,
)
from agents.verification.prompts.system_prompt import VERIFICATION_AGENT_SYSTEM_PROMPT, SYSTEM_PROMPT_VERSION
from agents.verification.prompts.tool_guide import VERIFICATION_AGENT_TOOL_GUIDE, TOOL_GUIDE_VERSION
from agents.verification.state import InvestigationThreadState, VerificationWorkflowState
from agents.verification.subgraph import build_investigation_subgraph
from agents.verification.tools.registry import VerificationToolContext, VerificationToolRegistry
from app.core.config import get_settings
from app.core.exceptions import AgentExecutionLimitError
from app.core.logging import get_logger
from app.db.models import (
    CrossInvestigationConflictRecord,
    InvestigationFindingRecord,
    InvestigationTaskRecord,
)
from app.graph.read_only import ReadOnlyEvidenceGraphReader
from app.llm.base import LLMProviderAdapter
from app.llm.usage_tracker import LLMUsageTracker
from app.orchestrator.verification_orchestrator import (
    VerificationOrchestratorService,
    get_pending_clarification_ids,
)
from app.schemas.intake import IntakePackage
from app.schemas.verification import ConflictResolutionStatus, ConflictType, ThreadType
from app.services.dossier import DossierGeneratorService
from app.services.verification_audit import VerificationAuditService

logger = get_logger(__name__)

_DEFAULT_THREADS = [
    (
        ThreadType.REVENUE,
        "Verify whether incoming credits and sales invoices represent supported revenue vs advances, loans, or owner transfers.",
        "High financial significance and direct impact on revenue support.",
        "HIGH",
    ),
    (
        ThreadType.EXPENSES,
        "Verify outgoing payments, supplier invoices, and cost-of-goods vs capital/personal outflows in business context.",
        "Distinguish operating expenses from inventory, owner drawings, or uncorroborated outflows.",
        "HIGH",
    ),
    (
        ThreadType.TRANSACTIONS,
        "Trace payment-to-invoice/order allocations, potential duplicate records, and alternative transaction paths.",
        "Ensure transactions are not double-counted or misallocated.",
        "HIGH",
    ),
    (
        ThreadType.ORDERS,
        "Investigate order lifecycle, advance/partial payments, and fulfillment/delivery evidence.",
        "Contextualize payment timing against order execution.",
        "MEDIUM",
    ),
    (
        ThreadType.COUNTERPARTIES,
        "Examine customer, supplier, and related-party relationships, payer identities, and provenance.",
        "Verify whether payers match customers and whether related-party links have legitimate business context.",
        "MEDIUM",
    ),
]


_COMPLETED_TASK_STATUSES = {"COMPLETED", "COMPLETED_QUALIFIED", "ESCALATED"}
_FAILED_TASK_STATUSES = {"FAILED", "CANCELLED", "BLOCKED_DEPENDENCY"}
_MAX_DYNAMIC_DISPATCH_ROUNDS = 3
_MAX_CONFLICT_RESOLUTION_ROUNDS = 2


def _leading_assessment_clause(text: str) -> str:
    """Return the uppercased leading classification token/clause before explanatory sentences."""
    cleaned = (text or "").strip().upper()
    if not cleaned:
        return ""
    for sep in (".", ":", ";"):
        if sep in cleaned:
            cleaned = cleaned.split(sep, 1)[0].strip()
    return cleaned


def _classify_validity_polarity(text: str) -> str:
    """Classify structured validity polarity from the leading clause without scanning prose."""
    lead = _leading_assessment_clause(text)
    if not lead:
        return "NEUTRAL"
    first_tok = lead.split()[0]
    invalid_prefixes = ("INVALID", "CONTRADICTED", "FALSE", "DISPUTED")
    if any(first_tok.startswith(p) for p in invalid_prefixes) or any(
        lead.startswith(p) for p in invalid_prefixes
    ):
        return "INVALID"
    if first_tok.startswith("VALID") or lead.startswith("VALID"):
        return "VALID"
    return "NEUTRAL"


def _classify_consistency_polarity(text: str) -> str:
    """Classify structured consistency polarity from the leading clause without scanning prose."""
    lead = _leading_assessment_clause(text)
    if not lead:
        return "NEUTRAL"
    first_tok = lead.split()[0]
    inconsistent_prefixes = ("INCONSISTENT", "CONTRADICTED", "UNLINKED", "BROKEN")
    if any(first_tok.startswith(p) for p in inconsistent_prefixes) or any(
        lead.startswith(p) for p in inconsistent_prefixes
    ):
        return "INCONSISTENT"
    if first_tok.startswith("CONSISTENT") or lead.startswith("CONSISTENT"):
        return "CONSISTENT"
    return "NEUTRAL"


def _evaluate_pair_conflict(
    fa: InvestigationFindingRecord, fb: InvestigationFindingRecord
) -> tuple[str, str] | None:
    """Determine if two cross-thread findings are genuinely logically incompatible.

    Returns (conflict_type, description) or None if compatible.
    Never classifies findings as conflicting merely because their statuses differ,
    because they share background evidence references, or because an explanatory
    sentence contains a keyword such as 'contradicted'.
    """
    if fa.finding_status == "SUPERSEDED" or fb.finding_status == "SUPERSEDED":
        return None
    claims_a = {c.strip() for c in fa.claim_references_csv.split(",") if c.strip()}
    claims_b = {c.strip() for c in fb.claim_references_csv.split(",") if c.strip()}
    ev_a = {e.strip() for e in fa.supporting_evidence_refs_csv.split(",") if e.strip()}
    ev_b = {e.strip() for e in fb.supporting_evidence_refs_csv.split(",") if e.strip()}

    claim_overlap = sorted(claims_a & claims_b)
    ev_overlap = sorted(ev_a & ev_b)

    # If both findings declare claim_references_csv and their claims do not overlap,
    # they address distinct financial subjects even if they share background evidence.
    if claims_a and claims_b and not claim_overlap:
        return None
    if not claim_overlap and not ev_overlap:
        return None

    val_pol_a = _classify_validity_polarity(fa.validity_assessment)
    val_pol_b = _classify_validity_polarity(fb.validity_assessment)
    cons_pol_a = _classify_consistency_polarity(fa.consistency_assessment)
    cons_pol_b = _classify_consistency_polarity(fb.consistency_assessment)
    int_a = (fa.integrity_assessment or "NONE").strip().upper()
    int_b = (fb.integrity_assessment or "NONE").strip().upper()
    str_a = (fa.evidence_strength or "").strip().upper()
    str_b = (fb.evidence_strength or "").strip().upper()

    # 1. FACTUAL conflict: requires overlapping claims (or shared evidence when claims are unspecified)
    if (claim_overlap or (not claims_a and not claims_b and ev_overlap)) and (
        (val_pol_a == "VALID" and val_pol_b == "INVALID")
        or (val_pol_b == "VALID" and val_pol_a == "INVALID")
    ):
        return (
            ConflictType.FACTUAL.value,
            f"Factual validity conflict on {claim_overlap or ev_overlap}: "
            f"{fa.thread_id}='{fa.validity_assessment}' vs {fb.thread_id}='{fb.validity_assessment}'.",
        )

    # 2. RELATIONSHIP conflict: structured consistency polarity directly contradicts on overlapping claims
    if (claim_overlap or (not claims_a and not claims_b and ev_overlap)) and (
        (cons_pol_a == "CONSISTENT" and cons_pol_b == "INCONSISTENT")
        or (cons_pol_b == "CONSISTENT" and cons_pol_a == "INCONSISTENT")
    ):
        return (
            ConflictType.RELATIONSHIP.value,
            f"Relationship consistency conflict on {claim_overlap or ev_overlap}: "
            f"{fa.thread_id}='{fa.consistency_assessment}' vs {fb.thread_id}='{fb.consistency_assessment}'.",
        )

    # 3. EVIDENCE_PROVENANCE conflict: strong provenance vs unsupported/owner-statement on overlapping claims,
    # or integrity disagreement when both findings address the exact same claim scope.
    strong_prov = {"SOURCE_ATTESTED", "INDEPENDENTLY_CONFIRMED", "THIRD_PARTY_CORROBORATED"}
    weak_prov = {"UNSUPPORTED", "OWNER_STATEMENT"}
    same_claim_scope = bool(claims_a and claims_b and claims_a == claims_b)
    if (claim_overlap or (not claims_a and not claims_b and ev_overlap)) and (
        (str_a in strong_prov and str_b in weak_prov)
        or (str_b in strong_prov and str_a in weak_prov)
        or (
            same_claim_scope
            and (
                (int_a != "NONE" and int_b == "NONE" and fb.finding_status == "VERIFIED")
                or (int_b != "NONE" and int_a == "NONE" and fa.finding_status == "VERIFIED")
            )
        )
    ):
        return (
            ConflictType.EVIDENCE_PROVENANCE.value,
            f"Evidence provenance conflict on {claim_overlap or ev_overlap}: "
            f"{fa.thread_id}=({fa.evidence_strength}, {fa.integrity_assessment}) vs "
            f"{fb.thread_id}=({fb.evidence_strength}, {fb.integrity_assessment}).",
        )

    # 4. INTERPRETATION conflict: mutually incompatible conclusions on overlapping claims
    # (e.g., VERIFIED vs DISPUTED/ESCALATED/UNRESOLVED; VERIFIED vs QUALIFIED alone is NOT a conflict)
    incompatible_pairs = {
        ("VERIFIED", "DISPUTED"),
        ("VERIFIED", "ESCALATED"),
        ("VERIFIED", "UNRESOLVED"),
    }
    pair = (fa.finding_status, fb.finding_status)
    rev_pair = (fb.finding_status, fa.finding_status)
    if claim_overlap and (pair in incompatible_pairs or rev_pair in incompatible_pairs):
        return (
            ConflictType.INTERPRETATION.value,
            f"Interpretation conflict on claims {claim_overlap}: "
            f"{fa.thread_id}='{fa.finding_status}' vs {fb.thread_id}='{fb.finding_status}'.",
        )

    return None


def build_verification_coordinator_graph(
    *,
    llm: LLMProviderAdapter,
    registry: VerificationToolRegistry,
    db: Session,
    graph_reader: ReadOnlyEvidenceGraphReader,
    intake: IntakePackage | None,
    orchestrator: Any,
    session_factory: Callable[[], Session] | None = None,
    neo4j_client: Any = None,
    evidence_llm: LLMProviderAdapter | None = None,
    deadline_monotonic: float | None = None,
):
    """Compile the main Verification Agent Audit Coordinator LangGraph."""
    settings = get_settings()
    deadline = (
        deadline_monotonic
        if deadline_monotonic is not None
        else (time.monotonic() + float(settings.verification_agent_execution_timeout_seconds))
    )
    coordinator_instruction = (
        f"[Nidhara Verification Agent Coordinator v{SYSTEM_PROMPT_VERSION} | Tool Guide v{TOOL_GUIDE_VERSION}]\n\n"
        f"{VERIFICATION_AGENT_SYSTEM_PROMPT}\n\n"
        f"{VERIFICATION_AGENT_TOOL_GUIDE}"
    )

    def plan_investigation_node(state: VerificationWorkflowState) -> dict[str, Any]:
        if time.monotonic() > deadline:
            raise AgentExecutionLimitError("Bravest coordinator exceeded execution deadline before planning.")
        audit_service = VerificationAuditService(db)
        overview = graph_reader.get_graph_overview(
            business_id=state["business_id"],
            graph_version=state["graph_version"],
        )
        vp = state["verification_package"]
        business_context = {
            "graph_overview": overview,
            "unresolved_relationships_count": len(vp.get("unresolved_relationships", [])),
            "duplicate_candidates_count": len(vp.get("duplicate_candidates", [])),
            "construction_warnings": vp.get("construction_warnings", []),
            "business_profile": (
                intake.business_profile.model_dump(mode="json") if intake else {}
            ),
        }

        plan: list[dict[str, Any]] = []
        target_entities = vp.get("entities_created", [])[:10]
        for ttype, objective, reason, priority in _DEFAULT_THREADS:
            thread_id = f"{ttype.value.lower()}_thread"
            task = audit_service.create_task(
                verification_id=state["verification_id"],
                workflow_id=state["workflow_id"],
                business_id=state["business_id"],
                thread_id=thread_id,
                thread_type=ttype.value,
                target_entities=target_entities,
                objective=objective,
                reason=reason,
                priority=priority,
                dependencies=[],
                graph_version=state["graph_version"],
            )
            plan.append(
                {
                    "task_id": task.task_id,
                    "thread_id": thread_id,
                    "thread_type": ttype.value,
                    "objective": objective,
                    "reason": reason,
                    "priority": priority,
                    "target_entities": target_entities,
                }
            )

        audit_service.record_audit_event(
            verification_id=state["verification_id"],
            workflow_id=state["workflow_id"],
            business_id=state["business_id"],
            event_type="INVESTIGATION_PLAN_CREATED",
            actor_agent="verification_agent_coordinator",
            graph_version=state["graph_version"],
            summary=f"Dispatched {len(plan)} investigation threads for graph_version={state['graph_version']}.",
        )
        try:
            db.commit()
        except Exception:
            db.rollback()
            raise
        return {
            "business_context": business_context,
            "investigation_plan": plan,
            "status": "INVESTIGATING",
        }

    def _run_single_thread(
        plan_item: dict[str, Any],
        state: VerificationWorkflowState,
        thread_db: Session,
    ) -> dict[str, Any]:
        thread_id = plan_item["thread_id"]
        thread_type = plan_item["thread_type"]
        task_id = plan_item["task_id"]

        thread_audit = VerificationAuditService(thread_db)
        thread_audit.update_task_status(
            business_id=state["business_id"],
            task_id=task_id,
            status="RUNNING",
        )
        thread_orchestrator = (
            VerificationOrchestratorService(thread_db)
            if isinstance(orchestrator, VerificationOrchestratorService)
            else orchestrator
        )
        ctx = VerificationToolContext(
            verification_id=state["verification_id"],
            workflow_id=state["workflow_id"],
            business_id=state["business_id"],
            graph_version=state["graph_version"],
            db=thread_db,
            graph_reader=graph_reader,
            audit_service=thread_audit,
            intake=intake,
            orchestrator=thread_orchestrator,
            calling_agent=f"verification_agent_{thread_id}",
            thread_id=thread_id,
            task_id=task_id,
        )
        usage_tracker = LLMUsageTracker(thread_db)
        subgraph = build_investigation_subgraph(
            llm=llm,
            registry=registry,
            ctx=ctx,
            usage_tracker=usage_tracker,
            deadline_monotonic=deadline,
        )

        resumed_clar = state.get("resumed_clarification_context")
        is_clar_resume = bool(
            resumed_clar and thread_id in set(state.get("threads_to_recheck") or [])
        )
        if is_clar_resume and resumed_clar is not None:
            questions_asked = [resumed_clar["clarification_id"]]
            responses_received = [resumed_clar["owner_response"]]
            if resumed_clar["disposition"] == "OWNER_UNAVAILABLE":
                disp_guidance = (
                    "the owner responded that they cannot recall or provide records (OWNER_UNAVAILABLE): "
                    "preserve the literal response as a T4 OWNER_STATEMENT, record the underlying "
                    "transaction/claim as evidence_strength=UNSUPPORTED with independent_corroboration=NONE, "
                    "and do not re-ask the same question without new evidence, "
                )
            elif resumed_clar["disposition"] == "EXPIRED_OR_CANCELLED":
                disp_guidance = (
                    "the clarification expired or was cancelled without an owner response (EXPIRED_OR_CANCELLED): "
                    "do not fabricate an OWNER_STATEMENT, and record the underlying claim as evidence_strength=UNSUPPORTED, "
                )
            else:
                disp_guidance = (
                    "treat it strictly as an owner assertion (OWNER_STATEMENT / T4, never independent verification). "
                    "If the clarification asked multiple questions or listed multiple affected records, check whether "
                    "the owner response actually addresses every item: reassess only the answered items using the "
                    "response and independent evidence; do NOT assume OWNER_RESPONDED resolves unanswered items; "
                    "do NOT infer commercial purpose from counterparty relationship alone; record unanswered transaction "
                    "purposes as UNRESOLVED while preserving bank-level cash movement evidence; and do not re-ask the "
                    "same unanswered questions without new information. Then "
                )
            user_prompt = (
                f"Resume investigation thread '{thread_id}' ({thread_type}) "
                f"for verification_id='{state['verification_id']}', business_id='{state['business_id']}', "
                f"graph_version='{state['graph_version']}', investigation_task_id='{task_id}'.\n"
                f"Owner clarification '{resumed_clar['clarification_id']}' received ({resumed_clar['disposition']}). "
                f"Call get_owner_response(business_id='{state['business_id']}', clarification_id='{resumed_clar['clarification_id']}'), "
                f"{disp_guidance}"
                "re-examine the graph, record updated findings with record_investigation_finding, and record your decision."
            )
        else:
            questions_asked = []
            responses_received = []
            user_prompt = (
                f"You are running investigation thread '{thread_id}' ({thread_type}) "
                f"for verification_id='{state['verification_id']}', "
                f"business_id='{state['business_id']}', "
                f"graph_version='{state['graph_version']}', "
                f"investigation_task_id='{task_id}'.\n"
                f"Objective: {plan_item['objective']}\n"
                f"Business Context Summary: {state['business_context']}\n"
                "Use read-only graph tools and document tools to investigate, "
                "record structured findings with record_investigation_finding, "
                "and record your stopping/routing decision with record_investigation_decision."
            )

        initial_thread_state: InvestigationThreadState = {
            "thread_id": thread_id,
            "thread_type": thread_type,
            "task_id": task_id,
            "objectives": plan_item["objective"],
            "target_entities": plan_item.get("target_entities", []),
            "visited_nodes": [],
            "visited_relationships": [],
            "retrieved_evidence_refs": [],
            "tool_execution_ids": [],
            "questions_asked": questions_asked,
            "responses_received": responses_received,
            "findings": [],
            "unresolved_issues": [],
            "coverage": {},
            "status": "RUNNING",
            "iterations": 0,
            "tool_calls_count": 0,
            "messages": [{"role": "user", "content": user_prompt}],
            "pending_tool_calls": [],
            "stop_action": None,
            "clarification_requested": False,
            "pending_clarification_id": None,
            "evidence_challenge_requested": False,
            "pending_evidence_message_id": None,
            "escalated_for_review": False,
        }
        final_thread = subgraph.invoke(
            initial_thread_state,
            config={"recursion_limit": settings.verification_agent_max_thread_iterations * 3 + 10},
        )
        return {
            "thread_id": thread_id,
            "thread_type": thread_type,
            "task_id": task_id,
            "status": final_thread["status"],
            "iterations": final_thread["iterations"],
            "tool_calls_count": final_thread["tool_calls_count"],
            "visited_nodes": final_thread["visited_nodes"],
            "visited_relationships": final_thread["visited_relationships"],
            "pending_clarification_id": final_thread.get("pending_clarification_id"),
            "pending_evidence_message_id": final_thread.get("pending_evidence_message_id"),
            "escalated_for_review": final_thread.get("escalated_for_review", False),
        }

    def _collect_eligible_tasks(state: VerificationWorkflowState) -> tuple[list[dict[str, Any]], bool]:
        """Collect eligible PENDING tasks whose dependencies are satisfied, plus any recheck threads."""
        audit_service = VerificationAuditService(db)
        all_tasks = db.scalars(
            select(InvestigationTaskRecord)
            .where(
                InvestigationTaskRecord.verification_id == state["verification_id"],
                InvestigationTaskRecord.business_id == state["business_id"],
            )
            .order_by(InvestigationTaskRecord.id)
        ).all()
        status_by_id = {t.task_id: t.status for t in all_tasks}
        already_dispatched = set(state.get("dispatched_task_ids") or [])
        recheck = set(state.get("threads_to_recheck") or [])

        if recheck:
            plan_items = [
                {
                    "task_id": t.task_id,
                    "thread_id": t.thread_id,
                    "thread_type": t.thread_type,
                    "objective": t.objective,
                    "reason": t.reason,
                    "priority": t.priority,
                    "target_entities": [e for e in t.target_entities_csv.split(",") if e],
                }
                for t in all_tasks
                if t.thread_id in recheck
            ]
            return plan_items, False

        eligible: list[dict[str, Any]] = []
        has_blocked = False
        for t in all_tasks:
            if t.status != "PENDING" or t.task_id in already_dispatched:
                continue
            deps = [d.strip() for d in t.dependency_task_ids_csv.split(",") if d.strip()]
            if any(status_by_id.get(d) in _FAILED_TASK_STATUSES for d in deps):
                audit_service.update_task_status(
                    business_id=state["business_id"],
                    task_id=t.task_id,
                    status="BLOCKED_DEPENDENCY",
                    outcome_summary=f"Prerequisite task failed or blocked: {deps}",
                )
                has_blocked = True
                continue
            if all(status_by_id.get(d) in _COMPLETED_TASK_STATUSES for d in deps):
                eligible.append(
                    {
                        "task_id": t.task_id,
                        "thread_id": t.thread_id,
                        "thread_type": t.thread_type,
                        "objective": t.objective,
                        "reason": t.reason,
                        "priority": t.priority,
                        "target_entities": [e for e in t.target_entities_csv.split(",") if e],
                    }
                )
            else:
                has_blocked = True
        return eligible, has_blocked

    def dispatch_threads_node(state: VerificationWorkflowState) -> dict[str, Any]:
        plan, _ = _collect_eligible_tasks(state)
        new_results: list[dict[str, Any]] = []

        if session_factory is not None and len(plan) > 1:
            # Ensure any pending coordinator-side tasks (initial or dynamic) are committed
            # so independent worker sessions can read and update them.
            try:
                db.commit()
            except Exception:
                db.rollback()
                raise

            max_workers = min(settings.verification_agent_max_parallel_threads, len(plan))
            with ThreadPoolExecutor(max_workers=max_workers) as executor:
                futures = {}
                for item in plan:
                    def _task_runner(p: dict[str, Any] = item) -> dict[str, Any]:
                        tdb = session_factory()
                        try:
                            res = _run_single_thread(p, state, tdb)
                            tdb.commit()
                            return res
                        except Exception:
                            tdb.rollback()
                            raise
                        finally:
                            tdb.close()

                    futures[executor.submit(_task_runner)] = item["thread_id"]
                for fut in as_completed(futures):
                    new_results.append(fut.result())

            # Refresh coordinator session identity map with worker-committed rows
            db.expire_all()
        else:
            for item in plan:
                new_results.append(_run_single_thread(item, state, db))

        # Merge updated thread results into existing results by thread_id
        merged_by_tid = {r["thread_id"]: r for r in state.get("thread_results", [])}
        for r in new_results:
            merged_by_tid[r["thread_id"]] = r
        results = list(merged_by_tid.values())

        dispatched = set(state.get("dispatched_task_ids") or [])
        for r in new_results:
            if r.get("task_id"):
                dispatched.add(r["task_id"])

        total_iters = state["iterations"] + sum(r["iterations"] for r in new_results)
        total_tools = state["tool_calls_count"] + sum(r["tool_calls_count"] for r in new_results)
        new_clar_ids = [
            r["pending_clarification_id"]
            for r in new_results
            if r.get("pending_clarification_id")
        ]
        db_pending_clars = get_pending_clarification_ids(
            db,
            verification_id=state["verification_id"],
            workflow_id=state["workflow_id"],
        )
        all_pending_clars: list[str] = []
        for cid in [*db_pending_clars, *new_clar_ids]:
            if cid not in all_pending_clars:
                all_pending_clars.append(cid)
        pending_clar = all_pending_clars[0] if all_pending_clars else None
        pending_ev = next(
            (r["pending_evidence_message_id"] for r in new_results if r.get("pending_evidence_message_id")),
            None,
        )

        return {
            "thread_results": results,
            "dispatched_task_ids": sorted(dispatched),
            "dynamic_dispatch_rounds": state.get("dynamic_dispatch_rounds", 0) + 1,
            "iterations": total_iters,
            "tool_calls_count": total_tools,
            "pending_clarification_id": pending_clar,
            "pending_clarification_ids": all_pending_clars,
            "pending_evidence_message_id": pending_ev,
            "resumed_clarification_context": None,
            "threads_to_recheck": [],
        }

    def resolve_conflicts_node(state: VerificationWorkflowState) -> dict[str, Any]:
        audit_service = VerificationAuditService(db)
        findings = db.scalars(
            select(InvestigationFindingRecord)
            .where(InvestigationFindingRecord.verification_id == state["verification_id"])
            .order_by(InvestigationFindingRecord.id)
        ).all()

        detected_conflicts: list[dict[str, Any]] = []
        for i in range(len(findings)):
            for j in range(i + 1, len(findings)):
                fa, fb = findings[i], findings[j]
                if fa.thread_id == fb.thread_id:
                    continue
                eval_res = _evaluate_pair_conflict(fa, fb)
                if eval_res is None:
                    continue
                ctype, desc = eval_res
                conflict = audit_service.create_conflict(
                    verification_id=state["verification_id"],
                    workflow_id=state["workflow_id"],
                    business_id=state["business_id"],
                    conflict_type=ctype,
                    thread_a_id=fa.thread_id,
                    thread_b_id=fb.thread_id,
                    finding_a_id=fa.finding_id,
                    finding_b_id=fb.finding_id,
                    description=desc,
                    graph_version=state["graph_version"],
                )
                detected_conflicts.append(
                    {
                        "conflict_id": conflict.conflict_id,
                        "conflict_type": conflict.conflict_type,
                        "resolution_status": conflict.resolution_status,
                        "finding_a_id": fa.finding_id,
                        "finding_b_id": fb.finding_id,
                    }
                )

        return {"conflicts": detected_conflicts}

    def attempt_conflict_resolution_node(state: VerificationWorkflowState) -> dict[str, Any]:
        audit_service = VerificationAuditService(db)
        open_conflicts = db.scalars(
            select(CrossInvestigationConflictRecord).where(
                CrossInvestigationConflictRecord.verification_id == state["verification_id"],
                CrossInvestigationConflictRecord.resolution_status == ConflictResolutionStatus.OPEN.value,
            )
        ).all()
        if not open_conflicts:
            return {}

        rounds = state.get("conflict_resolution_rounds", 0)
        if rounds >= _MAX_CONFLICT_RESOLUTION_ROUNDS:
            # Preserve unresolved/escalated status explicitly instead of dropping
            for c in open_conflicts:
                fa = db.scalar(select(InvestigationFindingRecord).where(InvestigationFindingRecord.finding_id == c.finding_a_id))
                fb = db.scalar(select(InvestigationFindingRecord).where(InvestigationFindingRecord.finding_id == c.finding_b_id))
                should_escalate = (
                    (fa and (fa.finding_status == "ESCALATED" or fa.integrity_assessment != "NONE"))
                    or (fb and (fb.finding_status == "ESCALATED" or fb.integrity_assessment != "NONE"))
                )
                final_res_status = (
                    ConflictResolutionStatus.ESCALATED.value
                    if should_escalate
                    else ConflictResolutionStatus.UNRESOLVED.value
                )
                audit_service.update_conflict_resolution(
                    business_id=state["business_id"],
                    conflict_id=c.conflict_id,
                    new_status=final_res_status,
                    resolution_notes="Conflict resolution budget reached; preserving disagreement.",
                    resolved_by="verification_agent_coordinator",
                )
            return {"conflict_resolution_rounds": rounds + 1}

        ctx = VerificationToolContext(
            verification_id=state["verification_id"],
            workflow_id=state["workflow_id"],
            business_id=state["business_id"],
            graph_version=state["graph_version"],
            db=db,
            graph_reader=graph_reader,
            audit_service=audit_service,
            intake=intake,
            orchestrator=orchestrator,
            calling_agent="verification_agent_coordinator",
            thread_id="coordinator",
        )
        usage_tracker = LLMUsageTracker(db)
        conflict_tools = registry.get_llm_tool_definitions(
            names={
                "get_node_details",
                "expand_node",
                "get_document_details",
                "compare_financial_records",
                "create_investigation_task",
                "update_conflict_resolution",
                "record_investigation_decision",
            }
        )
        conflict_payload = [
            {
                "conflict_id": c.conflict_id,
                "conflict_type": c.conflict_type,
                "finding_a_id": c.finding_a_id,
                "finding_b_id": c.finding_b_id,
                "description": c.description,
            }
            for c in open_conflicts
        ]
        response = llm.generate_with_tools(
            system_instruction=coordinator_instruction,
            messages=[
                {
                    "role": "user",
                    "content": (
                        f"Resolve or classify OPEN cross-investigation conflicts for verification_id='{state['verification_id']}', "
                        f"business_id='{state['business_id']}', graph_version='{state['graph_version']}'.\n"
                        f"Open conflicts: {conflict_payload}\n"
                        "For each conflict, either call create_investigation_task if additional evidence could resolve it, "
                        "or call update_conflict_resolution with RESOLVED, PARTIALLY_RESOLVED, MULTIPLE_EXPLANATIONS, UNRESOLVED, or ESCALATED. "
                        "Never manufacture consensus."
                    ),
                }
            ],
            tools=conflict_tools,
        )
        usage_tracker.record_usage(
            workflow_id=state["workflow_id"],
            business_id=state["business_id"],
            provider=response.provider,
            model=response.model,
            usage=response.usage,
            agent_name="verification_agent",
        )
        calls_executed = 0
        for tc in response.tool_calls:
            registry.execute(
                ctx=ctx,
                tool_name=tc.name,
                raw_args=tc.arguments,
                iteration=state["iterations"] + 1,
            )
            calls_executed += 1

        # Refresh conflicts summary in state
        all_conflicts = db.scalars(
            select(CrossInvestigationConflictRecord)
            .where(CrossInvestigationConflictRecord.verification_id == state["verification_id"])
            .order_by(CrossInvestigationConflictRecord.id)
        ).all()
        return {
            "conflicts": [
                {
                    "conflict_id": c.conflict_id,
                    "conflict_type": c.conflict_type,
                    "resolution_status": c.resolution_status,
                    "finding_a_id": c.finding_a_id,
                    "finding_b_id": c.finding_b_id,
                }
                for c in all_conflicts
            ],
            "conflict_resolution_rounds": rounds + 1,
            "iterations": state["iterations"] + 1,
            "tool_calls_count": state["tool_calls_count"] + calls_executed,
        }

    def synthesize_audit_node(state: VerificationWorkflowState) -> dict[str, Any]:
        audit_service = VerificationAuditService(db)
        findings = db.scalars(
            select(InvestigationFindingRecord)
            .where(InvestigationFindingRecord.verification_id == state["verification_id"])
            .order_by(InvestigationFindingRecord.id)
        ).all()

        ctx = VerificationToolContext(
            verification_id=state["verification_id"],
            workflow_id=state["workflow_id"],
            business_id=state["business_id"],
            graph_version=state["graph_version"],
            db=db,
            graph_reader=graph_reader,
            audit_service=audit_service,
            intake=intake,
            orchestrator=orchestrator,
            calling_agent="verification_agent_coordinator",
            thread_id="coordinator",
        )
        usage_tracker = LLMUsageTracker(db)
        synthesis_tools = registry.get_llm_tool_definitions(
            names={
                "record_owner_interpretation",
                "record_investigation_decision",
                "generate_verified_evidence_dossier",
            }
        )
        findings_summary = [
            {
                "finding_id": f.finding_id,
                "thread_id": f.thread_id,
                "status": f.finding_status,
                "strength": f.evidence_strength,
                "summary": f.reasoning_summary,
            }
            for f in findings
        ]
        messages = [
            {
                "role": "user",
                "content": (
                    f"Synthesize final audit for verification_id='{state['verification_id']}', "
                    f"business_id='{state['business_id']}', graph_version='{state['graph_version']}'.\n"
                    f"Persisted findings: {findings_summary}\n"
                    f"Detected conflicts: {state['conflicts']}\n"
                    "Call record_owner_interpretation to record the business-context financial interpretation "
                    "(never claiming owner approval is independent verification) and then call "
                    "generate_verified_evidence_dossier."
                ),
            }
        ]
        response = llm.generate_with_tools(
            system_instruction=coordinator_instruction,
            messages=messages,
            tools=synthesis_tools,
        )
        usage_tracker.record_usage(
            workflow_id=state["workflow_id"],
            business_id=state["business_id"],
            provider=response.provider,
            model=response.model,
            usage=response.usage,
            agent_name="verification_agent",
        )

        dossier_id: str | None = None
        calls_executed = 0
        for tc in response.tool_calls:
            res = registry.execute(
                ctx=ctx,
                tool_name=tc.name,
                raw_args=tc.arguments,
                iteration=state["iterations"] + 1,
            )
            calls_executed += 1
            if tc.name == "generate_verified_evidence_dossier" and "dossier_id" in res:
                dossier_id = res["dossier_id"]

        if dossier_id is None:
            dossier = DossierGeneratorService(db).generate_and_persist(
                verification_id=state["verification_id"],
                graph_version=state["graph_version"],
                intake=intake,
            )
            dossier_id = dossier.dossier_id

        final_status = "COMPLETED"
        has_escalated_task = (
            db.scalar(
                select(InvestigationTaskRecord.id).where(
                    InvestigationTaskRecord.verification_id == state["verification_id"],
                    InvestigationTaskRecord.status == "ESCALATED",
                )
            )
            is not None
        )
        has_awaiting_clar = (
            db.scalar(
                select(InvestigationTaskRecord.id).where(
                    InvestigationTaskRecord.verification_id == state["verification_id"],
                    InvestigationTaskRecord.status == "AWAITING_CLARIFICATION",
                )
            )
            is not None
            or bool(
                get_pending_clarification_ids(
                    db,
                    verification_id=state["verification_id"],
                    workflow_id=state["workflow_id"],
                )
            )
        )
        if has_escalated_task or any(r.get("escalated_for_review") for r in state["thread_results"]):
            final_status = "ESCALATED"
        elif has_awaiting_clar:
            final_status = "COMPLETED_QUALIFIED"

        return {
            "dossier_id": dossier_id,
            "status": final_status,
            "iterations": state["iterations"] + 1,
            "tool_calls_count": state["tool_calls_count"] + calls_executed,
        }

    def pause_clarification_node(state: VerificationWorkflowState) -> dict[str, Any]:
        pending_ids = get_pending_clarification_ids(
            db,
            verification_id=state["verification_id"],
            workflow_id=state["workflow_id"],
        )
        if not pending_ids and state.get("pending_clarification_id"):
            pending_ids = [state["pending_clarification_id"]]  # type: ignore[list-item]
        return {
            "status": "AWAITING_CLARIFICATION",
            "pending_clarification_ids": pending_ids,
            "pending_clarification_id": pending_ids[0] if pending_ids else None,
        }

    def pause_evidence_response_node(state: VerificationWorkflowState) -> dict[str, Any]:
        return {"status": "AWAITING_EVIDENCE_RESPONSE"}

    def cross_examine_evidence_node(state: VerificationWorkflowState) -> dict[str, Any]:
        audit_service = VerificationAuditService(db)
        dispatched = orchestrator.dispatch_pending_evidence_messages(
            verification_id=state["verification_id"],
            neo4j_client=neo4j_client,
            llm=evidence_llm,
        )
        new_gv = state["graph_version"]
        has_unresolved_msg = False
        for msg in dispatched:
            if msg.status in {"PENDING", "FAILED"}:
                has_unresolved_msg = True
            if msg.resulting_graph_version and msg.resulting_graph_version != new_gv:
                new_gv = msg.resulting_graph_version
                audit_service.record_audit_event(
                    verification_id=state["verification_id"],
                    workflow_id=state["workflow_id"],
                    business_id=state["business_id"],
                    event_type="GRAPH_VERSION_REASSESSMENT_STARTED",
                    actor_agent="verification_agent_coordinator",
                    target_entity_type="graph_version",
                    target_entity_id=new_gv,
                    graph_version=new_gv,
                    summary=f"Evidence Agent created '{new_gv}'; resuming verification investigation.",
                )

        if has_unresolved_msg:
            return {
                "cross_exam_rounds": state.get("cross_exam_rounds", 0) + 1,
                "status": "AWAITING_EVIDENCE_RESPONSE",
            }

        # Resume only threads affected by changed entities (conservative fallback when impact is unknown)
        if new_gv != state["graph_version"]:
            msg_to_thread = {
                str(r["pending_evidence_message_id"]): str(r["thread_id"])
                for r in state.get("thread_results", [])
                if r.get("pending_evidence_message_id") and r.get("thread_id")
            }
            changed_ids: set[str] = set()
            requesting_thread_ids: set[str] = set()
            for msg in dispatched:
                if msg.resulting_graph_version == new_gv:
                    tid_for_msg = getattr(msg, "thread_id", None) or msg_to_thread.get(msg.message_id)
                    if tid_for_msg:
                        requesting_thread_ids.add(str(tid_for_msg))
                    for tid in (getattr(msg, "target_ids_csv", "") or "").split(","):
                        if tid.strip():
                            changed_ids.add(tid.strip())
                    resp_payload = getattr(msg, "response_payload_json", None)
                    if isinstance(resp_payload, dict):
                        for cid in (resp_payload.get("changed_record_ids") or []):
                            if cid:
                                changed_ids.add(str(cid))
            recheck_threads = select_affected_thread_ids(
                db=db,
                verification_id=state["verification_id"],
                workflow_id=state["workflow_id"],
                graph_version=new_gv,
                changed_ids=changed_ids,
                requesting_thread_ids=requesting_thread_ids,
            )
            recheck_set = set(recheck_threads)
            for t_row in db.scalars(
                select(InvestigationTaskRecord).where(
                    InvestigationTaskRecord.verification_id == state["verification_id"],
                    InvestigationTaskRecord.thread_id.in_(list(recheck_set)),
                )
            ).all():
                if t_row.status in {"COMPLETED", "COMPLETED_QUALIFIED", "AWAITING_EVIDENCE_REWORK"}:
                    t_row.status = "PENDING"
        else:
            recheck_threads = [
                r["thread_id"]
                for r in state.get("thread_results", [])
                if r.get("pending_evidence_message_id")
            ]

        return {
            "graph_version": new_gv,
            "pending_evidence_message_id": None,
            "cross_exam_rounds": state.get("cross_exam_rounds", 0) + 1,
            "threads_to_recheck": recheck_threads,
        }

    def route_after_threads(state: VerificationWorkflowState) -> str:
        if state.get("pending_evidence_message_id"):
            if state.get("cross_exam_rounds", 0) >= 2 or neo4j_client is None:
                return "pause_evidence_response"
            return "cross_examine_evidence"

        # Allow any independent eligible threads to run before deciding whether to pause or synthesize.
        if (
            state.get("dynamic_dispatch_rounds", 0)
            < min(_MAX_DYNAMIC_DISPATCH_ROUNDS, settings.verification_agent_max_iterations)
            and state["tool_calls_count"] < settings.verification_agent_max_tool_calls
        ):
            eligible, _ = _collect_eligible_tasks(state)
            if eligible:
                return "dispatch_threads"

        pending_ids = get_pending_clarification_ids(
            db,
            verification_id=state["verification_id"],
            workflow_id=state["workflow_id"],
        )
        if pending_ids or state.get("pending_clarification_id") or state.get("pending_clarification_ids"):
            if can_release_qualified_snapshot(
                db=db,
                verification_id=state["verification_id"],
                workflow_id=state["workflow_id"],
                business_id=state["business_id"],
                graph_version=state["graph_version"],
                graph_reader=graph_reader,
            ):
                return "resolve_conflicts"
            return "pause_clarification"
        return "resolve_conflicts"

    def route_after_cross_exam(state: VerificationWorkflowState) -> str:
        if state.get("status") == "AWAITING_EVIDENCE_RESPONSE":
            return "pause_evidence_response"
        if state.get("threads_to_recheck"):
            return "dispatch_threads"
        return "resolve_conflicts"

    def route_after_conflicts(state: VerificationWorkflowState) -> str:
        open_cnt = db.scalar(
            select(CrossInvestigationConflictRecord).where(
                CrossInvestigationConflictRecord.verification_id == state["verification_id"],
                CrossInvestigationConflictRecord.resolution_status == ConflictResolutionStatus.OPEN.value,
            )
        )
        if open_cnt is not None:
            return "attempt_conflict_resolution"
        return "synthesize_audit"

    def route_after_conflict_resolution(state: VerificationWorkflowState) -> str:
        eligible, _ = _collect_eligible_tasks(state)
        if eligible and state.get("dynamic_dispatch_rounds", 0) < _MAX_DYNAMIC_DISPATCH_ROUNDS:
            return "dispatch_threads"
        open_cnt = db.scalar(
            select(CrossInvestigationConflictRecord).where(
                CrossInvestigationConflictRecord.verification_id == state["verification_id"],
                CrossInvestigationConflictRecord.resolution_status == ConflictResolutionStatus.OPEN.value,
            )
        )
        if open_cnt is not None and state.get("conflict_resolution_rounds", 0) <= _MAX_CONFLICT_RESOLUTION_ROUNDS:
            return "attempt_conflict_resolution"
        return "synthesize_audit"

    graph = StateGraph(VerificationWorkflowState)
    graph.add_node("plan_investigation", plan_investigation_node)
    graph.add_node("dispatch_threads", dispatch_threads_node)
    graph.add_node("cross_examine_evidence", cross_examine_evidence_node)
    graph.add_node("pause_clarification", pause_clarification_node)
    graph.add_node("pause_evidence_response", pause_evidence_response_node)
    graph.add_node("resolve_conflicts", resolve_conflicts_node)
    graph.add_node("attempt_conflict_resolution", attempt_conflict_resolution_node)
    graph.add_node("synthesize_audit", synthesize_audit_node)

    def route_entry(state: VerificationWorkflowState) -> str:
        if state.get("investigation_plan") and (
            state.get("threads_to_recheck") or state.get("dispatched_task_ids")
        ):
            return "dispatch_threads"
        return "plan_investigation"

    graph.set_conditional_entry_point(
        route_entry,
        {
            "plan_investigation": "plan_investigation",
            "dispatch_threads": "dispatch_threads",
        },
    )
    graph.add_edge("plan_investigation", "dispatch_threads")
    graph.add_conditional_edges(
        "dispatch_threads",
        route_after_threads,
        {
            "pause_clarification": "pause_clarification",
            "pause_evidence_response": "pause_evidence_response",
            "cross_examine_evidence": "cross_examine_evidence",
            "dispatch_threads": "dispatch_threads",
            "resolve_conflicts": "resolve_conflicts",
        },
    )
    graph.add_conditional_edges(
        "cross_examine_evidence",
        route_after_cross_exam,
        {
            "pause_evidence_response": "pause_evidence_response",
            "dispatch_threads": "dispatch_threads",
            "resolve_conflicts": "resolve_conflicts",
        },
    )
    graph.add_edge("pause_clarification", END)
    graph.add_edge("pause_evidence_response", END)
    graph.add_conditional_edges(
        "resolve_conflicts",
        route_after_conflicts,
        {
            "attempt_conflict_resolution": "attempt_conflict_resolution",
            "synthesize_audit": "synthesize_audit",
        },
    )
    graph.add_conditional_edges(
        "attempt_conflict_resolution",
        route_after_conflict_resolution,
        {
            "dispatch_threads": "dispatch_threads",
            "attempt_conflict_resolution": "attempt_conflict_resolution",
            "synthesize_audit": "synthesize_audit",
        },
    )
    graph.add_edge("synthesize_audit", END)
    return graph.compile()
