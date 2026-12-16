import uuid
from datetime import datetime, timezone
from typing import Any
from app.core.observability import trace_node
from app.db.session import SessionLocal
from app.db.models import Clarification
from app.schemas.state import EvidenceNode
from app.services.graph_store import EvidenceGraphManager
from app.services.ingestion import (
    stage_1_extract,
    stage_2_normalize,
    stage_3_plausibility_check,
    stage_4_assign_tier,
    stage_5_link_corroborations,
    normalize_amount,
    normalize_date,
    normalize_counterparty,
)


@trace_node("evidence", next_node_fn=lambda s, r: "readiness_coach")
def evidence_node(state: dict[str, Any]) -> dict[str, Any]:
    """
    Evidence Agent: owns EvidenceGraphManager (ONLY agent with write access).
    - If raw_input contains clarification_answer: applies tier/value update to the node.
    - Otherwise: executes the 6-stage ingestion & normalization pipeline and commits node/edges.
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
            owner_response = clar_ans.get("owner_response", "")
            corrected_amount = clar_ans.get("corrected_amount")
            supporting_photo = clar_ans.get("supporting_photo_provided", False)

            resolution = "tier_unchanged"
            updates: dict[str, Any] = {"last_modified_by": "owner_clarification"}

            if corrected_amount is not None:
                amt, _ = normalize_amount(corrected_amount)
                if amt is not None:
                    updates["amount"] = amt
                    resolution = "value_corrected"
            else:
                # Try parsing numeric amount from owner_response if node had None
                amt, _ = normalize_amount(owner_response)
                if amt is not None:
                    existing_node = manager.as_view().get_node(node_id) if node_id else None
                    if existing_node and existing_node.get("amount") is None:
                        updates["amount"] = amt
                        resolution = "value_corrected"

            if supporting_photo:
                updates["tier"] = "T2_owner_documentary"
                resolution = "tier_upgraded"
            elif "cannot" in owner_response.lower() or "unsure" in owner_response.lower():
                resolution = "node_flagged_unresolved"

            if node_id:
                existing_node = manager.as_view().get_node(node_id) or {}
                flags = list(existing_node.get("normalization_flags") or [])
                if "plausibility_flagged" in flags:
                    flags.remove("plausibility_flagged")
                if resolution == "node_flagged_unresolved" and "unresolved" not in flags:
                    flags.append("unresolved")
                updates["normalization_flags"] = flags
                manager.update_node(node_id, updates)
                manager.save()

            if exchange_id:
                try:
                    clar_row = (
                        db.query(Clarification)
                        .filter(Clarification.exchange_id == uuid.UUID(exchange_id))
                        .first()
                    )
                    if clar_row:
                        clar_row.owner_response = owner_response
                        clar_row.resolution = resolution
                        clar_row.timestamp_answered = datetime.now(timezone.utc)
                        db.commit()
                except Exception:
                    pass

            raw_input["clarification_resolved"] = True
            return {
                "raw_input": raw_input,
                "last_created_node_id": node_id,
            }

        # Case B: New evidence ingestion (6-stage pipeline)
        upload_ts = datetime.now(timezone.utc)
        source_type = raw_input.get("source_type", "manual_text")

        # Stage 1: Extraction [LLM]
        extracted, extract_flags = stage_1_extract(raw_input, session_id=session_id)
        extraction_failed = extracted is None

        if extraction_failed:
            node_id = str(uuid.uuid4())
            node = EvidenceNode(
                node_id=node_id,
                tier="T3_self_declared",
                category="revenue",
                description=raw_input.get("text") or raw_input.get("transcript") or "Manual review needed",
                source_type=source_type,
                media_url=raw_input.get("media_url"),
                normalization_flags=extract_flags,
                created_at=upload_ts,
                last_modified_by="evidence_agent",
            )
            manager.add_node(node)
            manager.save()
            raw_input["plausibility_flag"] = {
                "raised_by": "normalization_plausibility_check",
                "question": "We could not clearly read this entry. Could you confirm the amount, date, and party name?",
            }
            return {
                "raw_input": raw_input,
                "last_created_node_id": node_id,
            }

        # Stage 2: Field normalization [rule-based]
        norm_data, norm_flags = stage_2_normalize(extracted, user_id=user_id, upload_ts=upload_ts, db=db)

        # Stage 3: Plausibility check [LLM, gated]
        graph_view = manager.as_view()
        plausibility = stage_3_plausibility_check(
            norm_data, graph_view=graph_view, upload_ts=upload_ts, session_id=session_id
        )
        if plausibility and not plausibility.is_plausible:
            norm_flags.append("plausibility_flagged")
            raw_input["plausibility_flag"] = {
                "raised_by": "normalization_plausibility_check",
                "question": plausibility.proposed_question
                or f"Please confirm the amount ({norm_data.get('amount')}) and details for this entry.",
                "proposed_amount": plausibility.proposed_amount,
            }

        # Stage 4: Tier assignment [rule-based]
        tier = stage_4_assign_tier(
            source_type=source_type,
            confidence=extracted.confidence,
            extraction_failed=False,
        )

        # Construct node
        node_id = str(uuid.uuid4())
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
            media_url=raw_input.get("media_url"),
            normalization_flags=norm_flags,
            created_at=upload_ts,
            last_modified_by="evidence_agent",
        )

        # Stage 5: Linking [rule-based]
        corroborations = stage_5_link_corroborations(node, graph_view)

        # Stage 6: Graph commit
        manager.add_node(node)
        for src, dst, attrs in corroborations:
            manager.add_edge(src, dst, **attrs)
        manager.save()

        return {
            "raw_input": raw_input,
            "last_created_node_id": node_id,
        }
    finally:
        db.close()
