import uuid
from datetime import datetime, timezone
from typing import Any, Optional
from app.core.observability import trace_node
from app.db.session import SessionLocal
from app.db.models import Clarification
from app.schemas.state import EvidenceNode
from app.services.graph_store import EvidenceGraphManager
from app.services.ingestion import (
    ExtractionSchema,
    stage_1_extract,
    stage_2_normalize,
    stage_3_plausibility_check,
    stage_4_assign_tier,
    stage_5_link_corroborations,
    normalize_amount,
    normalize_date,
    normalize_counterparty,
)


def _ingest_single_item(
    *,
    item: dict[str, Any],
    user_id: str,
    session_id: str,
    manager: EvidenceGraphManager,
    db: Any,
) -> tuple[str, Optional[dict[str, Any]]]:
    upload_ts = datetime.now(timezone.utc)
    source_type = item.get("source_type", "manual_text")
    pre = item.get("pre_extracted")

    if pre:
        extracted = ExtractionSchema(
            document_type=pre.get("category") or "revenue",
            amount=str(pre["amount"]) if pre.get("amount") is not None else None,
            date=str(pre["date"]) if pre.get("date") is not None else None,
            counterparty_name=pre.get("counterparty_name"),
            direction=pre.get("direction"),
            description=pre.get("description") or "",
            confidence=pre.get("confidence") or "high",
        )
        extract_flags: list[str] = []
        extraction_failed = False
    else:
        extracted, extract_flags = stage_1_extract(item, session_id=session_id)
        extraction_failed = extracted is None

    if extraction_failed:
        node_id = str(uuid.uuid4())
        node = EvidenceNode(
            node_id=node_id,
            tier="T3_self_declared",
            category="revenue",
            description=item.get("text") or item.get("transcript") or "Manual review needed",
            source_type=source_type,
            media_url=item.get("media_url"),
            normalization_flags=extract_flags,
            created_at=upload_ts,
            last_modified_by="evidence_agent",
        )
        manager.add_node(node)
        manager.save()
        return node_id, {
            "raised_by": "normalization_plausibility_check",
            "question": "We could not clearly read this entry. Could you confirm the amount, date, and party name?",
            "related_node_id": node_id,
        }

    norm_data, norm_flags = stage_2_normalize(extracted, user_id=user_id, upload_ts=upload_ts, db=db)
    graph_view = manager.as_view()
    plausibility = stage_3_plausibility_check(
        norm_data, graph_view=graph_view, upload_ts=upload_ts, session_id=session_id
    )
    p_flag: Optional[dict[str, Any]] = None
    if plausibility and not plausibility.is_plausible:
        norm_flags.append("plausibility_flagged")
        p_flag = {
            "raised_by": "normalization_plausibility_check",
            "question": plausibility.proposed_question
            or f"Please confirm the amount ({norm_data.get('amount')}) and details for this entry.",
            "proposed_amount": plausibility.proposed_amount,
        }

    tier = stage_4_assign_tier(
        source_type=source_type,
        confidence=extracted.confidence,
        extraction_failed=False,
    )
    node_id = str(uuid.uuid4())
    if p_flag is not None:
        p_flag["related_node_id"] = node_id

    node = EvidenceNode(
        node_id=node_id,
        tier=tier,
        category=norm_data["category"],
        amount=norm_data["amount"],
        date=norm_data["date"],
        counterparty_raw=norm_data["counterparty_raw"],
        counterparty_normalized=norm_data["counterparty_normalized"],
        direction=norm_data["direction"],
        description=norm_data["description"],
        source_type=source_type,
        media_url=item.get("media_url"),
        normalization_flags=norm_flags,
        created_at=upload_ts,
        last_modified_by="evidence_agent",
    )
    corroborations = stage_5_link_corroborations(node, graph_view)
    manager.add_node(node)
    for src, dst, attrs in corroborations:
        manager.add_edge(src, dst, **attrs)
    manager.save()
    return node_id, p_flag


@trace_node("evidence", next_node_fn=lambda s, r: "readiness_coach")
def evidence_node(state: dict[str, Any]) -> dict[str, Any]:
    """
    Evidence Agent: owns EvidenceGraphManager (ONLY agent with write access).
    - If raw_input contains clarification_answer: validates & applies tier/value update to the node.
    - If batch_items is present: ingests all batch items into BTEG and records created_node_ids.
    - Otherwise: executes the 6-stage ingestion & normalization pipeline for raw_input.
    """
    user_id = state["user_id"]
    session_id = state["session_id"]
    raw_input = dict(state.get("raw_input") or {})

    db = SessionLocal()
    try:
        manager = EvidenceGraphManager(user_id=user_id, db=db)

        # Case A: Resuming after owner clarification
        clar_ans = raw_input.pop("clarification_answer", None)
        if clar_ans:
            exchange_id = clar_ans.get("exchange_id")
            node_id = clar_ans.get("related_node_id") or state.get("last_created_node_id")
            owner_response = (clar_ans.get("owner_response") or "").strip()
            corrected_amount = clar_ans.get("corrected_amount")
            supporting_photo = bool(clar_ans.get("supporting_photo_provided"))
            media_url = clar_ans.get("media_url")

            resolution = "tier_unchanged"
            updates: dict[str, Any] = {"last_modified_by": "owner_clarification"}

            unsure_tokens = ("cannot", "can't", "unsure", "don't know", "do not know", "not sure", "no idea")
            is_insufficient = not owner_response or any(tok in owner_response.lower() for tok in unsure_tokens)

            if corrected_amount is not None:
                amt, _ = normalize_amount(corrected_amount)
                if amt is not None:
                    updates["amount"] = amt
                    resolution = "value_corrected"
            elif not is_insufficient:
                amt, _ = normalize_amount(owner_response)
                if amt is not None:
                    existing_node = manager.as_view().get_node(node_id) if node_id else None
                    if existing_node and existing_node.get("amount") is None:
                        updates["amount"] = amt
                        resolution = "value_corrected"

            if supporting_photo or media_url:
                updates["tier"] = "T2_owner_documentary"
                if media_url:
                    updates["media_url"] = media_url
                resolution = "tier_upgraded"
            elif is_insufficient:
                resolution = "node_flagged_unresolved"

            if node_id:
                existing_node = manager.as_view().get_node(node_id) or {}
                flags = list(existing_node.get("normalization_flags") or [])
                if resolution != "node_flagged_unresolved" and "plausibility_flagged" in flags:
                    flags.remove("plausibility_flagged")
                if resolution == "value_corrected":
                    for f in ("amount_missing", "amount_parse_failed"):
                        if f in flags:
                            flags.remove(f)
                if resolution == "node_flagged_unresolved" and "unresolved" not in flags:
                    flags.append("unresolved")
                updates["normalization_flags"] = flags
                manager.update_node(node_id, updates)
                manager.save()

            if exchange_id:
                try:
                    clar_row = (
                        db.query(Clarification)
                        .filter(Clarification.exchange_id == uuid.UUID(str(exchange_id)))
                        .first()
                    )
                    if clar_row:
                        clar_row.owner_response = owner_response
                        clar_row.resolution = resolution
                        clar_row.timestamp_answered = datetime.now(timezone.utc)
                        db.commit()
                except Exception:
                    pass

            raw_input["clarification_resolved"] = resolution != "node_flagged_unresolved"
            raw_input["clarification_resolution"] = resolution
            return {
                "raw_input": raw_input,
                "last_created_node_id": node_id,
            }

        # Case B: Batch ingestion (Workflow 1 — Collection & Business Processing)
        batch_items = state.get("batch_items") or []
        if batch_items:
            created_ids = list(state.get("created_node_ids") or [])
            p_flags: list[dict[str, Any]] = []
            last_nid: Optional[str] = state.get("last_created_node_id")
            for item in batch_items:
                nid, p_flag = _ingest_single_item(
                    item=item,
                    user_id=user_id,
                    session_id=session_id,
                    manager=manager,
                    db=db,
                )
                created_ids.append(nid)
                last_nid = nid
                if p_flag:
                    p_flags.append(p_flag)
            if p_flags:
                raw_input["plausibility_flag"] = p_flags[0]
                raw_input["plausibility_flags"] = p_flags
            return {
                "raw_input": raw_input,
                "last_created_node_id": last_nid,
                "created_node_ids": created_ids,
            }

        # Case C: Single-item ingestion (conversational / direct)
        node_id, p_flag = _ingest_single_item(
            item=raw_input,
            user_id=user_id,
            session_id=session_id,
            manager=manager,
            db=db,
        )
        if p_flag:
            raw_input["plausibility_flag"] = p_flag
        created_ids = list(state.get("created_node_ids") or [])
        created_ids.append(node_id)
        return {
            "raw_input": raw_input,
            "last_created_node_id": node_id,
            "created_node_ids": created_ids,
        }
    finally:
        db.close()
