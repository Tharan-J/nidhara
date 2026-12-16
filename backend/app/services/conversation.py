import uuid
from datetime import datetime, timezone
from typing import Any, Optional
from sqlalchemy.orm import Session

from app.db.models import Business, ConversationSession, ConversationTurn


def _safe_uuid(val: Optional[str]) -> Optional[uuid.UUID]:
    if not val:
        return None
    try:
        return uuid.UUID(str(val))
    except Exception:
        return None


def get_or_create_session(
    db: Session,
    *,
    user_id: str,
    conversation_id: Optional[str] = None,
) -> ConversationSession:
    uid = _safe_uuid(user_id)
    if not uid:
        raise ValueError(f"Invalid user_id UUID: {user_id}")

    # Ensure business exists (auto-provision minimal placeholder if missing)
    biz = db.query(Business).filter(Business.user_id == uid).first()
    if not biz:
        biz = Business(user_id=uid, name="MSME Business", sector="general")
        db.add(biz)
        db.commit()

    cid = _safe_uuid(conversation_id)
    if cid:
        existing = (
            db.query(ConversationSession)
            .filter(ConversationSession.conversation_id == cid)
            .first()
        )
        if existing:
            return existing

    session = ConversationSession(
        conversation_id=cid or uuid.uuid4(),
        user_id=uid,
        status="active",
        collected_context_json={},
        missing_fields_json=[],
        pending_questions_json=[],
        evidence_candidates_json=[],
        agent_findings_json={},
        clarification_count=0,
        version=1,
    )
    db.add(session)
    db.commit()
    db.refresh(session)
    return session


def get_idempotent_turn_response(
    db: Session,
    *,
    conversation_id: uuid.UUID,
    idempotency_key: Optional[str],
) -> Optional[dict[str, Any]]:
    if not idempotency_key:
        return None
    row = (
        db.query(ConversationTurn)
        .filter(
            ConversationTurn.conversation_id == conversation_id,
            ConversationTurn.idempotency_key == idempotency_key,
            ConversationTurn.role == "user",
        )
        .first()
    )
    if row and row.response_payload_json:
        return dict(row.response_payload_json)
    return None


def get_recent_turns(
    db: Session,
    *,
    conversation_id: uuid.UUID,
    limit: int = 10,
) -> list[dict[str, Any]]:
    rows = (
        db.query(ConversationTurn)
        .filter(ConversationTurn.conversation_id == conversation_id)
        .order_by(ConversationTurn.turn_index.desc())
        .limit(limit)
        .all()
    )
    rows.reverse()
    return [
        {
            "turn_id": str(r.turn_id),
            "turn_index": r.turn_index,
            "role": r.role,
            "content": r.content,
            "language_code": r.language_code,
            "intent": r.intent,
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in rows
    ]


def append_turn(
    db: Session,
    *,
    conversation_id: uuid.UUID,
    role: str,
    content: str,
    language_code: str = "en",
    intent: Optional[str] = None,
    idempotency_key: Optional[str] = None,
    workflow_id: Optional[uuid.UUID] = None,
    response_payload: Optional[dict[str, Any]] = None,
) -> ConversationTurn:
    last = (
        db.query(ConversationTurn)
        .filter(ConversationTurn.conversation_id == conversation_id)
        .order_by(ConversationTurn.turn_index.desc())
        .first()
    )
    next_idx = (last.turn_index + 1) if last else 1
    turn = ConversationTurn(
        turn_id=uuid.uuid4(),
        conversation_id=conversation_id,
        turn_index=next_idx,
        idempotency_key=idempotency_key if role == "user" else None,
        role=role,
        content=content,
        language_code=language_code,
        intent=intent,
        workflow_id=workflow_id,
        response_payload_json=response_payload,
        created_at=datetime.now(timezone.utc),
    )
    db.add(turn)
    db.commit()
    db.refresh(turn)
    return turn


def save_session_state(
    db: Session,
    *,
    session: ConversationSession,
    status: str,
    current_intent: Optional[str],
    collected_context: dict[str, Any],
    missing_fields: list[str],
    pending_questions: list[dict[str, Any]],
    evidence_candidates: list[dict[str, Any]],
    agent_findings: dict[str, Any],
    clarification_count: int,
    active_workflow_id: Optional[uuid.UUID],
) -> ConversationSession:
    session.status = status
    session.current_intent = current_intent
    session.collected_context_json = collected_context
    session.missing_fields_json = missing_fields
    session.pending_questions_json = pending_questions
    session.evidence_candidates_json = evidence_candidates
    session.agent_findings_json = agent_findings
    session.clarification_count = clarification_count
    session.active_workflow_id = active_workflow_id
    session.version = (session.version or 1) + 1
    session.updated_at = datetime.now(timezone.utc)
    db.add(session)
    db.commit()
    db.refresh(session)
    return session
