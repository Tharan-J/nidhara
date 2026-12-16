import uuid
from datetime import date, datetime, timedelta, timezone
from typing import Any, Literal
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.llm import call_llm
from app.core.observability import trace_node
from app.db.models import Receivable, Business
from app.db.session import SessionLocal
from app.services.graph_store import load_graph_view


class DirectionClassification(BaseModel):
    direction_class: Literal["A_individual", "B_institutional"]
    reason: str = ""


class ReminderDraft(BaseModel):
    message: str


def compute_samadhaan_interest(amount: float, days_overdue: int) -> float:
    """
    MSME Samadhaan compound-style statutory interest formula per spec §8:
    amount * 3 * RBI_BANK_RATE * (days_overdue / 365)
    """
    if days_overdue <= 0 or amount <= 0:
        return 0.0
    return round(amount * 3.0 * settings.RBI_BANK_RATE * (days_overdue / 365.0), 2)


def _classify_direction_llm(
    counterparty: str, description: str, session_id: str | None
) -> Literal["A_individual", "B_institutional"]:
    prompt = (
        f"Counterparty: {counterparty}\nDescription: {description}\n"
        "Classify whether this receivable is from an individual/informal buyer ('A_individual') "
        "or an institutional/corporate/government/company buyer ('B_institutional', e.g., Pvt Ltd, Ltd, LLP, Textiles, Corp, Enterprises, invoice #). "
        'Return JSON: {"direction_class": "A_individual" | "B_institutional", "reason": "..."}'
    )
    parsed, ok = call_llm(
        agent_name="receivables_direction_classifier",
        messages=[
            {"role": "system", "content": "Classify MSME receivable counterparty. Return ONLY JSON."},
            {"role": "user", "content": prompt},
        ],
        session_id=session_id,
        response_model=DirectionClassification,
    )
    if ok and parsed:
        return parsed.direction_class
    # Deterministic fallback
    inst_keywords = ("ltd", "llp", "corp", "inc", "enterprises", "industries", "govt", "department", "pvt")
    if any(k in counterparty.lower() for k in inst_keywords):
        return "B_institutional"
    return "A_individual"


def _generate_reminder_llm(
    counterparty: str, amount: float, days_overdue: int, session_id: str | None
) -> str:
    prompt = (
        f"Write a polite, concise payment reminder message (WhatsApp/SMS style, under 50 words) "
        f"to {counterparty} for an overdue payment of ₹{amount:,.0f} ({days_overdue} days past due). "
        'Return JSON: {"message": "..."}'
    )
    parsed, ok = call_llm(
        agent_name="receivables_reminder_draft",
        messages=[
            {"role": "system", "content": "Draft polite MSME payment reminder. Return ONLY JSON."},
            {"role": "user", "content": prompt},
        ],
        session_id=session_id,
        response_model=ReminderDraft,
    )
    if ok and parsed:
        return parsed.message
    return f"Namaste {counterparty}, a gentle reminder regarding the pending payment of ₹{amount:,.0f} ({days_overdue} days overdue). Kindly let us know when we can expect it."


def _build_samadhaan_prefill(
    business: Business | None,
    counterparty: str,
    amount: float,
    due_date: date,
    days_overdue: int,
    description: str,
) -> dict[str, Any]:
    interest = compute_samadhaan_interest(amount, days_overdue)
    return {
        "portal": "MSME Samadhaan (Delayed Payment Monitoring System)",
        "supplier_name": business.name if business else "Unknown MSME",
        "supplier_pan": business.pan_number if business else None,
        "supplier_address": business.address if business else None,
        "buyer_name": counterparty,
        "principal_amount_inr": round(amount, 2),
        "due_date": due_date.isoformat(),
        "days_overdue": days_overdue,
        "rbi_bank_rate_pct": round(settings.RBI_BANK_RATE * 100, 2),
        "statutory_interest_inr": interest,
        "total_claim_inr": round(amount + interest, 2),
        "invoice_description": description,
    }


def scan_and_flag_receivables(
    user_id: str, db: Session, session_id: str | None = None
) -> list[dict[str, Any]]:
    """Rule-based detection + 2 LLM sub-steps for overdue receivables."""
    graph_view = load_graph_view(user_id=user_id, db=db)
    uid = uuid.UUID(user_id)
    business = db.query(Business).filter(Business.user_id == uid).first()
    today = date.today()
    flagged_results: list[dict[str, Any]] = []

    for node in graph_view.get_nodes():
        if node.get("category") not in {"receivable", "payable"}:
            continue
        amount = node.get("amount")
        if amount is None or float(amount) <= 0:
            continue

        # Determine due date: explicit date + 30 days (or created_at + 30 days)
        node_date_str = node.get("date")
        if node_date_str:
            try:
                base_date = date.fromisoformat(str(node_date_str))
            except ValueError:
                base_date = today - timedelta(days=35)
        else:
            created_str = node.get("created_at")
            try:
                base_date = datetime.fromisoformat(str(created_str)).date()
            except Exception:
                base_date = today - timedelta(days=35)

        due_date = base_date + timedelta(days=30)
        if due_date >= today:
            continue

        days_overdue = (today - due_date).days
        node_id = node["node_id"]
        counterparty = node.get("counterparty_raw") or node.get("counterparty_normalized") or "Unknown Buyer"
        description = node.get("description") or ""

        existing = (
            db.query(Receivable)
            .filter(Receivable.user_id == uid, Receivable.node_id == node_id)
            .first()
        )
        if existing:
            flagged_results.append(
                {
                    "receivable_id": str(existing.receivable_id),
                    "counterparty": existing.counterparty,
                    "amount": float(existing.amount or 0),
                    "direction_class": existing.direction_class,
                    "status": existing.status,
                }
            )
            continue

        direction_class = _classify_direction_llm(counterparty, description, session_id)
        prefill_json: dict[str, Any] = {}

        if direction_class == "A_individual":
            reminder = _generate_reminder_llm(counterparty, float(amount), days_overdue, session_id)
            prefill_json = {"reminder_draft": reminder, "days_overdue": days_overdue}
        elif direction_class == "B_institutional" and days_overdue > 45:
            prefill_json = _build_samadhaan_prefill(
                business, counterparty, float(amount), due_date, days_overdue, description
            )
        else:
            prefill_json = {"days_overdue": days_overdue, "note": "Institutional overdue <= 45 days"}

        rec = Receivable(
            receivable_id=uuid.uuid4(),
            user_id=uid,
            node_id=node_id,
            amount=float(amount),
            counterparty=counterparty,
            direction_class=direction_class,
            due_date=due_date,
            flagged_overdue_at=datetime.now(timezone.utc),
            status="flagged",
            samadhaan_prefill_json=prefill_json,
        )
        db.add(rec)
        db.commit()
        flagged_results.append(
            {
                "receivable_id": str(rec.receivable_id),
                "counterparty": counterparty,
                "amount": float(amount),
                "direction_class": direction_class,
                "status": "flagged",
            }
        )

    return flagged_results


@trace_node("receivables_monitor", next_node_fn=lambda s, r: "END")
def receivables_monitor_node(state: dict[str, Any]) -> dict[str, Any]:
    db = SessionLocal()
    try:
        flagged = scan_and_flag_receivables(
            user_id=state["user_id"],
            db=db,
            session_id=state.get("session_id"),
        )
        return {"receivables_result": flagged}
    finally:
        db.close()
