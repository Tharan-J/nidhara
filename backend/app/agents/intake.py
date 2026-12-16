import logging
import uuid
from typing import Any, Literal, Optional
from langgraph.types import interrupt
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.agents.orchestrator import run_conversational_orchestrator
from app.core.llm import call_llm
from app.core.observability import (
    current_conversation_id_var,
    current_turn_id_var,
    trace_node,
)
from app.core.sarvam import sarvam_client
from app.db.models import Business
from app.schemas.state import (
    CompletenessAssessment,
    ConversationalClaim,
    EvidenceCandidate,
    OrchestratorFindings,
    OrchestratorRequest,
)
from app.services.graph_store import load_graph_view
from app.services.conversation import (
    append_turn,
    get_idempotent_turn_response,
    get_or_create_session,
    get_recent_turns,
    save_session_state,
)

logger = logging.getLogger(__name__)

_UNCERTAIN_MARKERS = (
    "maybe",
    "perhaps",
    "might",
    "not sure",
    "unsure",
    "roughly",
    "approx",
    "approximately",
    "around",
    "guess",
    "don't know",
    "do not know",
    "unclear",
    "தெரியாது",
    "சுமார்",
    "இருக்கலாம்",
)


def _contains_uncertainty(text: str) -> bool:
    low = (text or "").lower()
    return any(marker in low for marker in _UNCERTAIN_MARKERS)


def _load_owner_context(db: Session, user_id: str) -> dict[str, Any]:
    try:
        uid = uuid.UUID(str(user_id))
        biz = db.query(Business).filter(Business.user_id == uid).first()
        view = load_graph_view(user_id=user_id, db=db)
        return {
            "business_name": biz.name if biz else None,
            "sector": biz.sector if biz else None,
            "address": biz.address if biz else None,
            "constitution": biz.constitution if biz else None,
            "evidence_summary": view.tier_breakdown(),
        }
    except Exception:
        return {}


class IntakeExtractionOutput(BaseModel):
    intent: Literal[
        "record_transaction",
        "business_intelligence",
        "loan_inquiry",
        "dossier_request",
        "receivables_inquiry",
        "clarification_reply",
        "status_check",
        "general_greeting",
    ]
    item: Optional[str] = None
    category: Optional[Literal["revenue", "expense", "receivable", "payable", "asset", "photo"]] = None
    amount: Optional[float] = None
    date_text: Optional[str] = None
    counterparty: Optional[str] = None
    payment_status: Optional[
        Literal["paid_cash", "paid_upi_bank", "credit_receivable", "credit_payable", "unknown"]
    ] = None
    due_date_text: Optional[str] = None
    stated_purpose: Optional[str] = None
    requested_amount: Optional[float] = None
    bi_metric: Optional[
        Literal["revenue", "expense", "profit", "cash_flow", "receivables", "trends", "comparison", "overview"]
    ] = None
    bi_period: Optional[
        Literal["today", "yesterday", "this_week", "last_week", "this_month", "last_month", "this_fy", "last_fy", "all_time"]
    ] = None
    natural_greeting_reply: Optional[str] = None


def _assess_completeness(
    intent: str,
    claim: dict[str, Any],
    has_media: bool,
    pending_questions: list[dict[str, Any]],
) -> CompletenessAssessment:
    missing_tx: list[str] = []
    if intent == "record_transaction":
        if not claim.get("item") and not claim.get("category"):
            missing_tx.append("item_or_description")
        if claim.get("amount") is None:
            missing_tx.append("amount")
        if not claim.get("counterparty"):
            missing_tx.append("counterparty")
        if not claim.get("payment_status") or claim.get("payment_status") == "unknown":
            missing_tx.append("payment_status")
        tx_complete = len(missing_tx) == 0
        conv_complete = tx_complete or has_media
    elif intent == "clarification_reply":
        tx_complete = True
        conv_complete = True
    else:
        tx_complete = False
        conv_complete = True

    return CompletenessAssessment(
        conversation_complete=conv_complete,
        transaction_complete=tx_complete,
        evidence_complete=False,  # Only persisted documentary/attested evidence satisfies this
        missing_transaction_fields=missing_tx,
        missing_evidence_requirements=[] if has_media else ["supporting_document_or_bank_record"],
    )


def _merge_claim(existing: dict[str, Any], extracted: IntakeExtractionOutput, turn_id: str) -> dict[str, Any]:
    merged = dict(existing or {})
    if not merged.get("claim_id"):
        merged["claim_id"] = str(uuid.uuid4())
    merged["source_turn_id"] = turn_id

    for field in (
        "item",
        "category",
        "amount",
        "date_text",
        "counterparty",
        "payment_status",
        "due_date_text",
        "stated_purpose",
        "requested_amount",
    ):
        val = getattr(extracted, field, None)
        if val is not None and val != "" and val != "unknown":
            merged[field] = val

    # Normalize category when payment is credit
    if merged.get("payment_status") == "credit_receivable":
        merged["category"] = "receivable"
    elif merged.get("payment_status") == "credit_payable":
        merged["category"] = "payable"
    elif not merged.get("category") and merged.get("item"):
        merged["category"] = "revenue"

    return merged


def _build_followup_question(
    missing_fields: list[str],
    claim: dict[str, Any],
    language_code: str,
    user_text: str = "",
    session_id: Optional[str] = None,
    owner_context: Optional[dict[str, Any]] = None,
    uncertain: bool = False,
) -> str:
    # Use LLM for natural conversational follow-up (matching backend-old intake tone)
    if session_id:
        uncertainty_note = (
            "The user sounded unsure/approximate — gently ask them to confirm the exact figure if they know it."
            if uncertain
            else ""
        )
        prompt = (
            f"You are Nidhara's Intake Agent, the sole user-facing voice-first companion for Indian MSME owners.\n"
            f"Respond naturally in language '{language_code}'. Keep it warm, respectful, and concise so it sounds natural via TTS.\n"
            f"Owner business context: {owner_context or {}}\n"
            f"User just said: {user_text}\n"
            f"Facts already collected (NEVER re-ask these): {claim}\n"
            f"Missing fields: {missing_fields}\n"
            f"{uncertainty_note}\n"
            "Ask ONE natural, conversational follow-up question for the highest-priority missing field. Do not use bullet lists or technical jargon."
        )
        reply, ok = call_llm(
            agent_name="intake_followup",
            messages=[
                {
                    "role": "system",
                    "content": "You are Nidhara's Intake Agent. Ask ONE warm, conversational question in the user's language.",
                },
                {"role": "user", "content": prompt},
            ],
            session_id=session_id,
        )
        if ok and isinstance(reply, str) and reply.strip():
            return reply.strip()

    # Deterministic fallback only if LLM is unavailable
    is_ta = language_code.startswith("ta")
    if "amount" in missing_fields and ("item_or_description" in missing_fields or not claim.get("amount")):
        if claim.get("item") and claim.get("counterparty"):
            return (
                f"{claim['counterparty']}க்கு எவ்வளவு {claim['item']} விற்றீர்கள், தொகை என்ன?"
                if is_ta
                else f"How much {claim['item']} was this with {claim['counterparty']}, and what was the amount?"
            )
        return (
            "இதன் தொகை மற்றும் விவரங்களைச் சொல்ல முடியுமா?"
            if is_ta
            else "What was the amount and item/details for this entry?"
        )
    if "counterparty" in missing_fields:
        return (
            "இது எந்த வாடிக்கையாளர் அல்லது சப்ளையருடன் நடந்தது?"
            if is_ta
            else "Who was the customer or supplier for this transaction?"
        )
    if "payment_status" in missing_fields:
        party = claim.get("counterparty") or "they"
        return (
            f"இது ரொக்கமா/UPI-யா, அல்லது {party} பிறகு பணம் தருவார்களா?"
            if is_ta
            else f"Was this a cash/UPI payment, or will {party} pay later?"
        )
    return (
        "தயவுசெய்து விடுபட்ட விவரங்களைப் பகிரவும்."
        if is_ta
        else "Could you share the remaining details for this entry?"
    )


def _to_bcp47(lang: str) -> str:
    if not lang:
        return "en-IN"
    return lang if "-" in lang else f"{lang}-IN"


def _synthesize_response(
    *,
    intent: str,
    user_text: str,
    findings: Optional[OrchestratorFindings],
    claim: dict[str, Any],
    language_code: str,
    session_id: str,
) -> str:
    if findings is None:
        return "Hello! Tell me about your sales, expenses, bills, or loan readiness questions."

    if findings.clarification_requirements:
        return findings.clarification_requirements[0].question

    # Ask LLM to craft a concise, warm, factual reply based ONLY on OrchestratorFindings
    prompt = (
        f"You are Nidhara, a helpful MSME financial companion. Reply naturally in language '{language_code}'.\n"
        f"User said: {user_text}\n"
        f"Intent: {intent}\n"
        f"Collected claim: {claim}\n"
        f"Specialist findings: {findings.model_dump_json()}\n"
        "Rules: Be concise (2-3 sentences). Only state facts present in Specialist findings. "
        "Do not invent amounts or promise loan approval. Remind gently if evidence is still self-declared (T3)."
    )
    reply, ok = call_llm(
        agent_name="intake_response",
        messages=[
            {"role": "system", "content": "You are Nidhara, a warm and concise MSME financial companion."},
            {"role": "user", "content": prompt},
        ],
        session_id=session_id,
    )
    if ok and isinstance(reply, str) and reply.strip():
        return reply.strip()

    # Deterministic fallback if LLM is unavailable
    if intent in ("business_intelligence", "status_check") and findings.evidence_summary:
        bi = findings.evidence_summary
        totals = bi.get("totals") or {}
        if not bi.get("has_any_data"):
            return bi.get("insufficient_data_reason") or "No financial evidence has been recorded yet."
        prov = bi.get("provenance_breakdown") or {}
        note = " (includes self-declared T3 estimates)" if prov.get("self_declared_revenue_inr", 0) > 0 else ""
        return (
            f"Revenue: ₹{totals.get('revenue_inr', 0):,.0f}, "
            f"Expenses: ₹{totals.get('expense_inr', 0):,.0f}, "
            f"Approx. Profit: ₹{totals.get('approximate_profit_inr', 0):,.0f}, "
            f"Receivables owed: ₹{totals.get('receivables_owed_inr', 0):,.0f}{note}."
        )
    if intent in ("loan_inquiry", "dossier_request") and findings.lsp_summary:
        decision = findings.lsp_summary.get("prudence_decision") or "assessed"
        return f"I reviewed your credit readiness ({decision}). Check the Schemes tab for matching options."
    if findings.receivables_flagged:
        return f"Recorded your credit entry and flagged {len(findings.receivables_flagged)} overdue/pending receivable(s)."
    if findings.evidence_node_ids:
        return "I have recorded this entry in your business evidence ledger."
    return "I have updated your request."


def handle_conversational_turn(
    db: Session,
    *,
    user_id: str,
    user_text: str,
    conversation_id: Optional[str] = None,
    language_code: str = "en",
    source_type: str = "manual_text",
    idempotency_key: Optional[str] = None,
    media_url: Optional[str] = None,
    image_base64: Optional[str] = None,
    mime_type: Optional[str] = None,
    want_tts: bool = False,
) -> dict[str, Any]:
    """
    Entry point for the conversational Intake Agent.
    Owns conversation persistence, multi-turn slot filling, completeness assessment,
    conditional Orchestrator invocation, and natural user response generation.
    """
    session = get_or_create_session(db, user_id=user_id, conversation_id=conversation_id)

    # Idempotent replay protection
    if idempotency_key:
        cached = get_idempotent_turn_response(
            db, conversation_id=session.conversation_id, idempotency_key=idempotency_key
        )
        if cached:
            return cached

    user_turn = append_turn(
        db,
        conversation_id=session.conversation_id,
        role="user",
        content=user_text,
        language_code=language_code,
        idempotency_key=idempotency_key,
    )

    conv_id_str = str(session.conversation_id)
    turn_id_str = str(user_turn.turn_id)
    conv_tok = current_conversation_id_var.set(conv_id_str)
    turn_tok = current_turn_id_var.set(turn_id_str)

    try:
        recent_turns = get_recent_turns(db, conversation_id=session.conversation_id, limit=10)
        owner_context = _load_owner_context(db, user_id)
        uncertain = _contains_uncertainty(user_text)
        collected_context = dict(session.collected_context_json or {})
        pending_questions = list(session.pending_questions_json or [])
        evidence_candidates = list(session.evidence_candidates_json or [])
        has_media = bool(image_base64 or media_url or source_type in ("invoice_photo", "receipt_photo", "handwritten_ledger_photo", "shop_photo"))

        # 1. Extract intent & slots using bounded history + accumulated context
        history_text = "\n".join(f"{t['role']}: {t['content']}" for t in recent_turns[-6:])
        extract_prompt = (
            f"Recent conversation:\n{history_text}\n\n"
            f"Accumulated context so far: {collected_context}\n"
            f"Pending clarification questions: {pending_questions}\n"
            f"Latest user message: {user_text}\n\n"
            "Classify intent and extract ONLY fields explicitly stated by the user (never invent values). "
            "If the user is answering a pending clarification question, set intent='clarification_reply'. "
            "If the user says 'pay later' / 'next week' / 'credit' / 'udhaar', set payment_status='credit_receivable'."
        )
        extracted, ok = call_llm(
            agent_name="intake_nlu",
            messages=[
                {"role": "system", "content": "Extract MSME intent and transaction slots. Return ONLY valid JSON."},
                {"role": "user", "content": extract_prompt},
            ],
            session_id=conv_id_str,
            response_model=IntakeExtractionOutput,
        )

        if not ok or extracted is None:
            # Safe rule-based fallback
            low_txt = user_text.lower()
            has_tx_signal = (
                has_media
                or any(ch.isdigit() for ch in low_txt)
                or any(
                    k in low_txt
                    for k in (
                        "sold",
                        "bought",
                        "paid",
                        "spent",
                        "received",
                        "rupees",
                        "rs ",
                        "₹",
                        "invoice",
                        "bill",
                        "receipt",
                    )
                )
            )
            intent = "clarification_reply" if pending_questions else (
                "dossier_request" if any(k in low_txt for k in ("dossier", "generate report", "lender report"))
                else "loan_inquiry" if any(k in low_txt for k in ("loan", "scheme", "mudra", "credit", "borrow"))
                else "receivables_inquiry" if any(k in low_txt for k in ("overdue", "receivable", "pending payment", "samadhaan", "owe me", "owes me"))
                else "business_intelligence" if any(
                    k in low_txt
                    for k in (
                        "revenue",
                        "expense",
                        "profit",
                        "spend",
                        "cost",
                        "trend",
                        "compare",
                        "month",
                        "week",
                        "transaction history",
                        "insight",
                        "analy",
                        "losing",
                        "loss",
                        "growing",
                        "growth",
                        "performance",
                        "summary",
                        "sales",
                        "income",
                        "earning",
                        "how much",
                        "cash flow",
                        "cashflow",
                    )
                )
                else "record_transaction" if has_tx_signal
                else "general_greeting"
            )
            extracted = IntakeExtractionOutput(intent=intent)
        else:
            intent = extracted.intent
            # Follow-up BI context: if user was just asking BI and sends a period/metric follow-up
            if (
                session.current_intent == "business_intelligence"
                and intent in ("general_greeting", "record_transaction", "status_check")
                and any(
                    k in user_text.lower()
                    for k in ("this month", "last month", "this week", "last week", "today", "yesterday", "this fy", "last fy", "what about", "how about")
                )
            ):
                intent = "business_intelligence"
            # If user was in the middle of filling a transaction, keep record_transaction intent
            elif (
                session.current_intent == "record_transaction"
                and session.status == "awaiting_user_input"
                and intent in ("general_greeting", "clarification_reply")
                and not pending_questions
            ):
                intent = "record_transaction"

        # Greeting / general conversation (no specialist agents needed)
        if intent == "general_greeting" and not has_media:
            reply_text = extracted.natural_greeting_reply
            if not reply_text:
                gen_reply, gen_ok = call_llm(
                    agent_name="intake_conversation",
                    messages=[
                        {
                            "role": "system",
                            "content": (
                                "You are Nidhara's Intake Agent, a warm voice-first companion for Indian MSME owners. "
                                f"Respond naturally in '{language_code}' in 1-2 short sentences suitable for TTS. "
                                "Never invent business facts."
                            ),
                        },
                        {
                            "role": "user",
                            "content": f"Owner context: {owner_context}\nRecent chat:\n{history_text}\nUser said: {user_text}",
                        },
                    ],
                    session_id=conv_id_str,
                )
                reply_text = (
                    gen_reply.strip()
                    if gen_ok and isinstance(gen_reply, str) and gen_reply.strip()
                    else "Hello! Tell me about your sales, expenses, bills, or loan readiness questions."
                )
            tts_b64 = sarvam_client.synthesize_speech(reply_text, target_language_code=_to_bcp47(language_code)) if want_tts else None
            response_payload = {
                "conversation_id": conv_id_str,
                "turn_id": turn_id_str,
                "workflow_id": None,
                "status": "completed",
                "intent": intent,
                "transcript": user_text if source_type == "voice_note" else None,
                "assistant_reply": reply_text,
                "tts_audio_b64": tts_b64,
                "completeness": CompletenessAssessment(conversation_complete=True).model_dump(),
                "agents_executed": [],
            }
            user_turn.intent = intent
            user_turn.response_payload_json = response_payload
            append_turn(db, conversation_id=session.conversation_id, role="assistant", content=reply_text, language_code=language_code, intent=intent)
            save_session_state(
                db,
                session=session,
                status="active",
                current_intent=intent,
                collected_context=collected_context,
                missing_fields=[],
                pending_questions=[],
                evidence_candidates=evidence_candidates,
                agent_findings=session.agent_findings_json or {},
                clarification_count=session.clarification_count or 0,
                active_workflow_id=None,
            )
            return response_payload

        # 2. Merge conversational claim (NOT persisted to EvidenceGraph yet)
        active_claim = _merge_claim(collected_context.get("active_claim") or {}, extracted, turn_id_str)
        collected_context["active_claim"] = active_claim
        if extracted.stated_purpose:
            collected_context["stated_purpose"] = extracted.stated_purpose
        if extracted.requested_amount is not None:
            collected_context["requested_amount"] = extracted.requested_amount

        completeness = _assess_completeness(intent, active_claim, has_media, pending_questions)

        # 3. If transaction is incomplete AND no media/photo was uploaded, ask contextual follow-up
        if intent == "record_transaction" and not completeness.transaction_complete and not has_media:
            followup = _build_followup_question(
                completeness.missing_transaction_fields,
                active_claim,
                language_code,
                user_text=user_text,
                session_id=conv_id_str,
                owner_context=owner_context,
                uncertain=uncertain,
            )
            tts_b64 = sarvam_client.synthesize_speech(followup, target_language_code=_to_bcp47(language_code)) if want_tts else None
            response_payload = {
                "conversation_id": conv_id_str,
                "turn_id": turn_id_str,
                "workflow_id": None,
                "status": "awaiting_user_input",
                "intent": intent,
                "transcript": user_text if source_type == "voice_note" else None,
                "assistant_reply": followup,
                "tts_audio_b64": tts_b64,
                "missing_fields": completeness.missing_transaction_fields,
                "collected_claim": active_claim,
                "completeness": completeness.model_dump(),
                "agents_executed": [],
            }
            user_turn.intent = intent
            user_turn.response_payload_json = response_payload
            append_turn(db, conversation_id=session.conversation_id, role="assistant", content=followup, language_code=language_code, intent=intent)
            save_session_state(
                db,
                session=session,
                status="awaiting_user_input",
                current_intent=intent,
                collected_context=collected_context,
                missing_fields=completeness.missing_transaction_fields,
                pending_questions=pending_questions,
                evidence_candidates=evidence_candidates,
                agent_findings=session.agent_findings_json or {},
                clarification_count=session.clarification_count or 0,
                active_workflow_id=None,
            )
            return response_payload

        # 4. Promote complete claim or uploaded media into an EvidenceCandidate & invoke Orchestrator
        workflow_id = str(uuid.uuid4())
        if intent in ("record_transaction",) or has_media:
            cand = EvidenceCandidate(
                candidate_id=str(uuid.uuid4()),
                source_type=source_type,
                text=user_text if has_media else None,
                transcript=user_text if source_type == "voice_note" else None,
                media_url=media_url,
                image_base64=image_base64,
                mime_type=mime_type,
                claim=ConversationalClaim(**active_claim),
                source_turn_id=turn_id_str,
            )
            evidence_candidates.append(cand.model_dump(mode="json", exclude={"image_base64"}))
            # Pass full candidate including image_base64 in-memory to orchestrator
            orch_candidates = [cand.model_dump(mode="json")]
        else:
            orch_candidates = []

        clar_answer = None
        if intent == "clarification_reply" and pending_questions:
            pq = pending_questions[0]
            clar_answer = {
                "exchange_id": pq.get("exchange_id"),
                "related_node_id": pq.get("related_node_id") or collected_context.get("last_created_node_id"),
                "owner_response": user_text,
                "corrected_amount": extracted.amount,
                "supporting_photo_provided": has_media,
                "media_url": media_url,
            }
        elif intent in ("business_intelligence", "status_check"):
            metric = extracted.bi_metric or collected_context.get("last_bi_metric")
            period = extracted.bi_period or collected_context.get("last_bi_period") or "all_time"
            bi_keywords = ("revenue", "earn", "sales", "expense", "spend", "cost", "profit", "cash", "owe", "receivable", "overdue", "trend", "compare", "month", "week", "year", "today", "yesterday")
            is_ambiguous = (
                intent == "business_intelligence"
                and metric is None
                and not any(k in user_text.lower() for k in bi_keywords)
            )
            if is_ambiguous:
                ambig_q = "Would you like to check your revenue, expenses, profit, or customer receivables?"
                tts_b64 = sarvam_client.synthesize_speech(ambig_q, target_language_code=_to_bcp47(language_code)) if want_tts else None
                response_payload = {
                    "conversation_id": conv_id_str,
                    "turn_id": turn_id_str,
                    "workflow_id": None,
                    "status": "awaiting_user_input",
                    "intent": intent,
                    "transcript": user_text if source_type == "voice_note" else None,
                    "assistant_reply": ambig_q,
                    "tts_audio_b64": tts_b64,
                    "completeness": CompletenessAssessment(conversation_complete=False).model_dump(),
                    "agents_executed": [],
                }
                user_turn.intent = intent
                user_turn.response_payload_json = response_payload
                append_turn(db, conversation_id=session.conversation_id, role="assistant", content=ambig_q, language_code=language_code, intent=intent)
                save_session_state(
                    db,
                    session=session,
                    status="awaiting_user_input",
                    current_intent="business_intelligence",
                    collected_context=collected_context,
                    missing_fields=["bi_metric"],
                    pending_questions=pending_questions,
                    evidence_candidates=evidence_candidates,
                    agent_findings=session.agent_findings_json or {},
                    clarification_count=session.clarification_count or 0,
                    active_workflow_id=None,
                )
                return response_payload

            if metric:
                collected_context["last_bi_metric"] = metric
            collected_context["last_bi_period"] = period
            collected_context["bi_period"] = period
            collected_context["bi_query"] = user_text

        req = OrchestratorRequest(
            conversation_id=conv_id_str,
            turn_id=turn_id_str,
            workflow_id=workflow_id,
            user_id=user_id,
            intent=intent,
            collected_context=collected_context,
            evidence_candidates=orch_candidates,
            has_media=has_media,
            clarification_answer=clar_answer,
        )
        findings = run_conversational_orchestrator(req)

        if findings.evidence_node_ids:
            collected_context["last_created_node_id"] = findings.evidence_node_ids[-1]

        new_pending = [c.model_dump(mode="json") for c in findings.clarification_requirements]
        clar_count = (session.clarification_count or 0) + (1 if new_pending else 0)
        if new_pending:
            collected_context["paused_workflow_id"] = findings.workflow_id
        else:
            collected_context.pop("paused_workflow_id", None)
        if not new_pending and intent in ("record_transaction", "clarification_reply"):
            collected_context.pop("active_claim", None)

        # Update evidence completeness from actual persisted EvidenceGraph tier breakdown
        if findings.evidence_summary and "tier_breakdown" in findings.evidence_summary:
            counts = (findings.evidence_summary.get("tier_breakdown") or {}).get("counts") or {}
            completeness.evidence_complete = (counts.get("T1_source_attested", 0) + counts.get("T2_owner_documentary", 0)) > 0

        reply_text = _synthesize_response(
            intent=intent,
            user_text=user_text,
            findings=findings,
            claim=active_claim,
            language_code=language_code,
            session_id=conv_id_str,
        )
        tts_b64 = sarvam_client.synthesize_speech(reply_text, target_language_code=_to_bcp47(language_code)) if want_tts else None

        final_status = "clarification_required" if new_pending else "completed"
        response_payload = {
            "conversation_id": conv_id_str,
            "turn_id": turn_id_str,
            "workflow_id": workflow_id,
            "session_id": workflow_id,
            "status": final_status,
            "intent": intent,
            "transcript": user_text if source_type == "voice_note" else None,
            "assistant_reply": reply_text,
            "tts_audio_b64": tts_b64,
            "clarification": new_pending[0] if new_pending else None,
            "last_created_node_id": collected_context.get("last_created_node_id"),
            "completeness": completeness.model_dump(),
            "agents_executed": findings.agents_executed,
            "findings": findings.model_dump(mode="json"),
        }

        user_turn.intent = intent
        user_turn.workflow_id = uuid.UUID(workflow_id)
        user_turn.response_payload_json = response_payload
        append_turn(
            db,
            conversation_id=session.conversation_id,
            role="assistant",
            content=reply_text,
            language_code=language_code,
            intent=intent,
            workflow_id=uuid.UUID(workflow_id),
        )
        save_session_state(
            db,
            session=session,
            status="awaiting_clarification" if new_pending else "active",
            current_intent=intent,
            collected_context=collected_context,
            missing_fields=[],
            pending_questions=new_pending,
            evidence_candidates=evidence_candidates[-10:],
            agent_findings=findings.model_dump(mode="json"),
            clarification_count=clar_count,
            active_workflow_id=uuid.UUID(workflow_id),
        )
        return response_payload
    finally:
        current_conversation_id_var.reset(conv_tok)
        current_turn_id_var.reset(turn_tok)


@trace_node("intake", next_node_fn=lambda s, r: "evidence")
def intake_node(state: dict[str, Any]) -> dict[str, Any]:
    """
    Legacy LangGraph node preserved for backward compatibility with build_orchestrator_graph().
    """
    pending = state.get("pending_clarifications") or []
    if pending:
        questions = [c.get("question", "") for c in pending]
        combined_q = " ".join(q for q in questions if q)
        tts_audio = None
        if (state.get("raw_input") or {}).get("want_tts"):
            tts_audio = sarvam_client.synthesize_speech(combined_q)

        owner_payload = interrupt(
            {
                "status": "clarification_required",
                "questions": pending,
                "message": combined_q,
                "tts_audio_b64": tts_audio,
            }
        )
        raw_input = dict(state.get("raw_input") or {})
        raw_input["clarification_answer"] = owner_payload
        return {
            "raw_input": raw_input,
            "pending_clarifications": [],
            "intake_response": {
                "status": "clarification_received",
                "owner_payload": owner_payload,
            },
        }

    return {
        "intake_response": {
            "status": "ingested",
            "source_type": (state.get("raw_input") or {}).get("source_type", "manual_text"),
        }
    }
