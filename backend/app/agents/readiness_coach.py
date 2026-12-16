import uuid
from datetime import datetime, timezone
from typing import Any
from app.core.observability import trace_node
from app.db.session import SessionLocal
from app.db.models import Clarification
from app.schemas.state import ClarificationExchange
from app.services.graph_store import load_graph_view


@trace_node(
    "readiness_coach",
    next_node_fn=lambda s, r: "intake" if r.get("pending_clarifications") else "receivables_monitor",
)
def readiness_coach_node(state: dict[str, Any]) -> dict[str, Any]:
    """
    Readiness Coach: gap detection only — NO graph write access.
    Reads EvidenceGraphView (read-only) and proposes ClarificationExchange items.
    """
    user_id = state["user_id"]
    session_id = state["session_id"]
    raw_input = dict(state.get("raw_input") or {})
    node_id = state.get("last_created_node_id")

    # If we just resolved a clarification in this turn, proceed to receivables_monitor
    if raw_input.get("clarification_resolved"):
        return {"pending_clarifications": []}

    db = SessionLocal()
    try:
        graph_view = load_graph_view(user_id=user_id, db=db)
        node = graph_view.get_node(node_id) if node_id else None
        proposals: list[dict[str, Any]] = []
        now = datetime.now(timezone.utc)

        # 1. Check plausibility flag from Stage 3
        plausibility_flag = raw_input.get("plausibility_flag")
        if plausibility_flag and node_id:
            ex = ClarificationExchange(
                exchange_id=str(uuid.uuid4()),
                session_id=session_id,
                raised_by="normalization_plausibility_check",
                question=plausibility_flag["question"],
                related_node_id=node_id,
                proposed_update={"proposed_amount": plausibility_flag.get("proposed_amount")},
                timestamp_asked=now,
            )
            proposals.append(ex.model_dump(mode="json"))

        # 2. Gap detection on the newly created node (tier vs claim)
        elif node and node_id:
            flags = node.get("normalization_flags") or []
            amount = node.get("amount")
            tier = node.get("tier")

            if "amount_missing" in flags or "amount_parse_failed" in flags:
                ex = ClarificationExchange(
                    exchange_id=str(uuid.uuid4()),
                    session_id=session_id,
                    raised_by="readiness_coach",
                    question=(
                        f"I recorded '{node.get('description') or 'this entry'}', "
                        "but the exact amount was unclear. What is the amount in INR?"
                    ),
                    related_node_id=node_id,
                    timestamp_asked=now,
                )
                proposals.append(ex.model_dump(mode="json"))
            elif tier == "T3_self_declared" and amount is not None and float(amount) >= 10000:
                ex = ClarificationExchange(
                    exchange_id=str(uuid.uuid4()),
                    session_id=session_id,
                    raised_by="readiness_coach",
                    question=(
                        f"You declared a {node.get('category')} of ₹{float(amount):,.0f} "
                        f"({node.get('description') or 'entry'}). Do you have a bill, receipt, or ledger photo "
                        "to upgrade this to documentary evidence (T2)?"
                    ),
                    related_node_id=node_id,
                    timestamp_asked=now,
                )
                proposals.append(ex.model_dump(mode="json"))

        # Persist proposed clarifications to DB
        for p in proposals:
            try:
                uid = uuid.UUID(user_id)
                sid = uuid.UUID(session_id)
                eid = uuid.UUID(p["exchange_id"])
            except Exception:
                continue
            db.add(
                Clarification(
                    exchange_id=eid,
                    session_id=sid,
                    user_id=uid,
                    raised_by=p["raised_by"],
                    question=p["question"],
                    related_node_id=p["related_node_id"],
                    timestamp_asked=now,
                )
            )
        if proposals:
            db.commit()

        return {"pending_clarifications": proposals}
    finally:
        db.close()
