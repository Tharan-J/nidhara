import base64
import re
import statistics
import unicodedata
import uuid
from datetime import datetime, date, timedelta, timezone
from typing import Literal, Optional, Any
from pydantic import BaseModel
from rapidfuzz import fuzz
from sqlalchemy.orm import Session

from app.core.llm import call_llm
from app.db.models import CounterpartyAlias
from app.schemas.state import EvidenceNode
from app.services.graph_store import EvidenceGraphView


class ExtractionSchema(BaseModel):
    document_type: Literal[
        "revenue", "expense", "receivable", "payable", "asset", "photo"
    ] = "revenue"
    amount: Optional[str] = None
    date: Optional[str] = None
    counterparty_name: Optional[str] = None
    counterparty_type: Optional[Literal["individual", "institutional", "unknown"]] = "unknown"
    direction: Optional[Literal["in", "out"]] = None
    description: str = ""
    confidence: Literal["high", "medium", "low"] = "medium"


class PlausibilityResult(BaseModel):
    is_plausible: bool
    flag_reason: Optional[str] = None
    proposed_amount: Optional[float] = None
    proposed_question: Optional[str] = None


# ── Stage 1: Extraction [LLM] ────────────────────────────────────────────────

def stage_1_extract(
    raw_input: dict[str, Any],
    session_id: Optional[str] = None,
) -> tuple[Optional[ExtractionSchema], list[str]]:
    """
    Extracts structured transaction/evidence fields using Gemini multimodal (photo)
    or text pass-through (voice/manual text). Retries once inside call_llm.
    """
    source_type = raw_input.get("source_type", "manual_text")
    text = raw_input.get("text") or raw_input.get("transcript") or ""
    image_b64 = raw_input.get("image_b64")
    mime_type = raw_input.get("mime_type", "image/jpeg")

    system_prompt = (
        "You are an Indian MSME financial document & transaction extractor. "
        "Extract structured fields as JSON matching this exact schema:\n"
        "{\n"
        '  "document_type": "revenue" | "expense" | "receivable" | "payable" | "asset" | "photo",\n'
        '  "amount": string or null (preserve digits as seen, e.g. "12500" or "₹12,500"),\n'
        '  "date": string or null (preserve date as seen, e.g. "12/11/2026"),\n'
        '  "counterparty_name": string or null,\n'
        '  "counterparty_type": "individual" | "institutional" | "unknown",\n'
        '  "direction": "in" | "out" | null,\n'
        '  "description": string,\n'
        '  "confidence": "high" | "medium" | "low"\n'
        "}\n"
        "If the input is ambiguous, blurry, or missing key figures, set confidence to 'low'. "
        "Return ONLY valid JSON."
    )

    user_content: list[dict[str, Any]] | str
    if image_b64:
        user_content = [
            {
                "type": "text",
                "text": f"Source type: {source_type}. Additional context: {text or 'None'}. Extract the financial evidence.",
            },
            {
                "type": "image_url",
                "image_url": {"url": f"data:{mime_type};base64,{image_b64}"},
            },
        ]
    else:
        user_content = f"Source type: {source_type}. Input text: {text}"

    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_content},
    ]

    parsed, ok = call_llm(
        agent_name="evidence_extraction",
        messages=messages,
        session_id=session_id,
        response_model=ExtractionSchema,
    )
    if not ok or parsed is None:
        return None, ["extraction_failed_manual_review"]
    return parsed, []


# ── Stage 2: Field normalization [rule-based, no LLM] ────────────────────────

_HONORIFICS_RE = re.compile(
    r"\b(sri|shri|smt|m/s|ms|mr|mrs|dr|ji|messrs)\b\.?", re.IGNORECASE
)


def normalize_amount(raw: Optional[str | float | int]) -> tuple[Optional[float], Optional[str]]:
    if raw is None or raw == "":
        return None, "amount_missing"
    if isinstance(raw, (int, float)):
        return float(raw), None

    # Normalize Unicode (handles Devanagari numerals like १२५०० -> 12500)
    normalized_chars = []
    for ch in str(raw):
        if ch.isdigit():
            try:
                normalized_chars.append(str(unicodedata.digit(ch)))
                continue
            except ValueError:
                pass
        normalized_chars.append(ch)
    s = unicodedata.normalize("NFKC", "".join(normalized_chars))

    # Strip currency symbols, commas, words like Rs, INR, /-
    s = re.sub(r"(?i)(rs\.?|inr|₹|/-)", "", s)
    s = s.replace(",", "").strip()
    match = re.search(r"-?\d+(?:\.\d+)?", s)
    if not match:
        return None, "amount_parse_failed"
    try:
        val = float(match.group(0))
        if val < 0:
            return None, "amount_negative"
        return val, None
    except ValueError:
        return None, "amount_parse_failed"


def normalize_date(raw: Optional[str], upload_ts: datetime) -> tuple[Optional[date], Optional[str]]:
    if not raw or not str(raw).strip():
        return None, "date_missing"
    s = unicodedata.normalize("NFKC", str(raw)).strip()

    full_formats = [
        "%Y-%m-%d",
        "%d/%m/%Y",
        "%d-%m-%Y",
        "%d.%m.%Y",
        "%d/%m/%y",
        "%d-%m-%y",
        "%d %b %Y",
        "%d %B %Y",
        "%d-%b-%Y",
    ]
    for fmt in full_formats:
        try:
            return datetime.strptime(s, fmt).date(), None
        except ValueError:
            continue

    # Missing year formats -> infer from upload_ts
    partial_formats = ["%d/%m", "%d-%m", "%d %b", "%d %B"]
    for fmt in partial_formats:
        try:
            dt = datetime.strptime(s, fmt)
            return date(upload_ts.year, dt.month, dt.day), "date_year_inferred"
        except ValueError:
            continue

    return None, "date_parse_failed"


def normalize_counterparty(
    raw: Optional[str],
    user_id: str,
    db: Optional[Session] = None,
) -> tuple[Optional[str], Optional[str]]:
    if not raw or not raw.strip():
        return None, "counterparty_missing"

    cleaned = _HONORIFICS_RE.sub("", raw)
    cleaned = re.sub(r"\s+", " ", cleaned).strip().lower()
    if not cleaned:
        return None, "counterparty_missing"

    if db is not None:
        uid = uuid.UUID(user_id)
        alias = (
            db.query(CounterpartyAlias)
            .filter(
                CounterpartyAlias.user_id == uid,
                CounterpartyAlias.raw_name == cleaned,
            )
            .first()
        )
        if alias:
            return alias.canonical_name, None

        # Also check existing canonical names for convergence
        existing = (
            db.query(CounterpartyAlias)
            .filter(CounterpartyAlias.user_id == uid)
            .all()
        )
        for row in existing:
            if fuzz.token_sort_ratio(cleaned, row.canonical_name) >= 85:
                # Cache this raw -> canonical mapping
                db.add(
                    CounterpartyAlias(
                        user_id=uid,
                        raw_name=cleaned,
                        canonical_name=row.canonical_name,
                    )
                )
                db.commit()
                return row.canonical_name, None

        # Register as new canonical name
        db.add(
            CounterpartyAlias(
                user_id=uid,
                raw_name=cleaned,
                canonical_name=cleaned,
            )
        )
        db.commit()

    return cleaned, None


def stage_2_normalize(
    extracted: ExtractionSchema,
    user_id: str,
    upload_ts: datetime,
    db: Optional[Session] = None,
) -> tuple[dict[str, Any], list[str]]:
    flags: list[str] = []

    amount, amt_flag = normalize_amount(extracted.amount)
    if amt_flag:
        flags.append(amt_flag)

    parsed_date, date_flag = normalize_date(extracted.date, upload_ts)
    if date_flag:
        flags.append(date_flag)

    cp_norm, cp_flag = normalize_counterparty(extracted.counterparty_name, user_id, db)
    if cp_flag:
        flags.append(cp_flag)

    return {
        "category": extracted.document_type,
        "amount": amount,
        "date": parsed_date,
        "counterparty_raw": extracted.counterparty_name,
        "counterparty_normalized": cp_norm,
        "direction": extracted.direction,
        "description": extracted.description,
        "confidence": extracted.confidence,
    }, flags


# ── Stage 3: Plausibility check [LLM, gated] ─────────────────────────────────

def _is_statistical_outlier(amount: Optional[float], graph_view: EvidenceGraphView, ref_date: datetime) -> bool:
    if amount is None:
        return False
    cutoff = (ref_date - timedelta(days=30)).date()
    trailing: list[float] = []
    for n in graph_view.get_nodes():
        n_amt = n.get("amount")
        n_date_str = n.get("date")
        if n_amt is None:
            continue
        if n_date_str:
            try:
                nd = date.fromisoformat(str(n_date_str))
                if nd < cutoff:
                    continue
            except ValueError:
                pass
        trailing.append(float(n_amt))

    if len(trailing) < 3:
        return False
    med = statistics.median(trailing)
    if med > 0 and amount > med * 3.0:
        return True
    return False


def stage_3_plausibility_check(
    normalized: dict[str, Any],
    graph_view: EvidenceGraphView,
    upload_ts: datetime,
    session_id: Optional[str] = None,
) -> Optional[PlausibilityResult]:
    """
    Gated LLM check: runs ONLY when extraction confidence is 'low' OR
    normalized amount is a statistical outlier vs trailing 30-day transactions.
    """
    confidence = normalized.get("confidence", "medium")
    amount = normalized.get("amount")
    is_outlier = _is_statistical_outlier(amount, graph_view, upload_ts)

    if confidence != "low" and not is_outlier:
        return None

    reason_hint = []
    if confidence == "low":
        reason_hint.append("extraction confidence is low")
    if is_outlier:
        reason_hint.append(f"amount {amount} is an outlier vs trailing 30-day history")

    prompt = (
        f"A transaction was extracted with {', '.join(reason_hint)}.\n"
        f"Category: {normalized.get('category')}, Amount: {amount}, "
        f"Date: {normalized.get('date')}, Counterparty: {normalized.get('counterparty_raw')}, "
        f"Description: {normalized.get('description')}.\n"
        "Respond with JSON:\n"
        "{\n"
        '  "is_plausible": boolean,\n'
        '  "flag_reason": string or null,\n'
        '  "proposed_amount": number or null,\n'
        '  "proposed_question": string (a short polite question to ask the business owner to confirm/clarify)\n'
        "}"
    )

    parsed, ok = call_llm(
        agent_name="normalization_plausibility_check",
        messages=[
            {"role": "system", "content": "You check MSME transaction plausibility. Return ONLY valid JSON."},
            {"role": "user", "content": prompt},
        ],
        session_id=session_id,
        response_model=PlausibilityResult,
    )
    if not ok or parsed is None:
        return PlausibilityResult(
            is_plausible=False,
            flag_reason="; ".join(reason_hint),
            proposed_amount=amount,
            proposed_question=f"Please confirm the details for '{normalized.get('description')}' (amount: {amount}).",
        )
    return parsed


# ── Stage 4: Tier assignment [rule-based, no LLM] ────────────────────────────

def stage_4_assign_tier(
    source_type: str, confidence: str, extraction_failed: bool = False
) -> Literal["T1_source_attested", "T3_owner_documentary", "T4_self_declared"]:
    if extraction_failed:
        return "T4_self_declared"
    if source_type in {"bank_integration", "bank_statement"}:
        return "T1_source_attested"
    if source_type in {
        "invoice_photo",
        "sales_invoice",
        "purchase_invoice",
        "receipt",
        "receipt_photo",
        "handwritten_ledger",
        "handwritten_ledger_photo",
        "shop_photo",
        "other_supporting",
    } and confidence in {"high", "medium"}:
        return "T3_owner_documentary"
    return "T4_self_declared"


# ── Stage 5: Linking [rule-based, no LLM] ────────────────────────────────────

def stage_5_link_corroborations(
    new_node: EvidenceNode,
    graph_view: EvidenceGraphView,
) -> list[tuple[str, str, dict[str, Any]]]:
    """
    Fuzzy match (rapidfuzz token_sort_ratio >= 80) on counterparty
    + amount tolerance (±2%) + date proximity (±3 days) against existing nodes.
    """
    edges: list[tuple[str, str, dict[str, Any]]] = []
    if not new_node.counterparty_normalized or new_node.amount is None or new_node.date is None:
        return edges

    for existing in graph_view.get_nodes():
        eid = existing["node_id"]
        if eid == new_node.node_id:
            continue
        e_cp = existing.get("counterparty_normalized")
        e_amt = existing.get("amount")
        e_date_raw = existing.get("date")
        if not e_cp or e_amt is None or not e_date_raw:
            continue

        score = fuzz.token_sort_ratio(new_node.counterparty_normalized, e_cp)
        if score < 80:
            continue

        e_amt_f = float(e_amt)
        if e_amt_f == 0:
            continue
        if abs(new_node.amount - e_amt_f) / e_amt_f > 0.02:
            continue

        try:
            e_date = date.fromisoformat(str(e_date_raw))
        except ValueError:
            continue
        if abs((new_node.date - e_date).days) > 3:
            continue

        edges.append(
            (
                new_node.node_id,
                eid,
                {"relation": "corroborates", "score": round(score / 100.0, 2)},
            )
        )
    return edges
