"""Handles Case Agent dossier completion events and owner-facing dossier explanations."""

from typing import Any
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.exceptions import IntakeAgentError
from app.core.logging import get_logger
from app.db.models import (
    CaseAssessmentRecord,
    CaseDossierVersionRecord,
    IntakeNotificationEventRecord,
)
from app.services.intake.notification_service import IntakeNotificationService

logger = get_logger(__name__)

_DOSSIER_READY_MESSAGES = {
    "en-IN": (
        "Your business assessment report has been prepared. It includes your financial summary, "
        "business assessment, supporting evidence and applicable government schemes. "
        "Would you like me to explain it?"
    ),
    "ta-IN": (
        "உங்கள் வணிக மதிப்பீட்டு அறிக்கை தயாராகிவிட்டது. இதில் உங்கள் நிதிச் சுருக்கம், வணிக மதிப்பீடு, "
        "ஆதாரங்கள் மற்றும் பொருந்தக்கூடிய அரசு திட்டங்கள் உள்ளன. இதை விளக்கட்டுமா?"
    ),
}


class IntakeEventHandler:
    """Processes internal agent completion events and delivers permitted notifications."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.notifications = IntakeNotificationService(db)

    def handle_dossier_completed(
        self,
        *,
        business_id: str,
        workflow_id: str,
        case_id: str,
        dossier_id: str,
    ) -> dict[str, Any]:
        """Track DOSSIER_GENERATED -> DOSSIER_READY -> NOTIFICATION_ELIGIBLE -> optional USER_NOTIFIED idempotently."""
        existing_gen = self.db.scalar(
            select(IntakeNotificationEventRecord).where(
                IntakeNotificationEventRecord.business_id == business_id,
                IntakeNotificationEventRecord.dossier_id == dossier_id,
                IntakeNotificationEventRecord.event_type == "DOSSIER_GENERATED",
            )
        )
        if existing_gen is not None:
            existing_notified = self.db.scalar(
                select(IntakeNotificationEventRecord).where(
                    IntakeNotificationEventRecord.business_id == business_id,
                    IntakeNotificationEventRecord.dossier_id == dossier_id,
                    IntakeNotificationEventRecord.event_type == "USER_NOTIFIED",
                )
            )
            pref = self.notifications.get_preference(business_id)
            return {
                "business_id": business_id,
                "case_id": case_id,
                "dossier_id": dossier_id,
                "opted_in": pref.opted_in,
                "notified": existing_notified is not None,
                "duplicate_prevented": True,
                "message": existing_notified.message_text if existing_notified else None,
            }

        pref = self.notifications.get_preference(business_id)
        lang = pref.preferred_language if pref.preferred_language in _DOSSIER_READY_MESSAGES else "en-IN"
        msg = _DOSSIER_READY_MESSAGES[lang]

        self.notifications.record_event(
            business_id=business_id,
            workflow_id=workflow_id,
            case_id=case_id,
            dossier_id=dossier_id,
            event_type="DOSSIER_GENERATED",
            eligible=pref.opted_in,
            delivered=False,
        )
        self.notifications.record_event(
            business_id=business_id,
            workflow_id=workflow_id,
            case_id=case_id,
            dossier_id=dossier_id,
            event_type="DOSSIER_READY",
            eligible=pref.opted_in,
            delivered=False,
        )
        self.notifications.record_event(
            business_id=business_id,
            workflow_id=workflow_id,
            case_id=case_id,
            dossier_id=dossier_id,
            event_type="NOTIFICATION_ELIGIBLE",
            eligible=pref.opted_in,
            delivered=False,
            metadata={"opted_in": pref.opted_in, "channel": pref.preferred_channel},
        )

        notified = False
        if pref.opted_in:
            self.notifications.record_event(
                business_id=business_id,
                workflow_id=workflow_id,
                case_id=case_id,
                dossier_id=dossier_id,
                event_type="USER_NOTIFIED",
                eligible=True,
                delivered=True,
                message_text=msg,
                metadata={"channel": pref.preferred_channel, "language": lang},
            )
            notified = True

        self.db.flush()
        return {
            "business_id": business_id,
            "case_id": case_id,
            "dossier_id": dossier_id,
            "opted_in": pref.opted_in,
            "notified": notified,
            "duplicate_prevented": False,
            "message": msg if notified else None,
        }

    def retry_pending_notifications(self, *, business_id: str | None = None) -> int:
        """Retry delivery for eligible NOTIFICATION_ELIGIBLE events that lack a USER_NOTIFIED record."""
        from datetime import datetime, timedelta, timezone

        now = datetime.now(timezone.utc)
        stmt = select(IntakeNotificationEventRecord).where(
            IntakeNotificationEventRecord.event_type == "NOTIFICATION_ELIGIBLE",
            IntakeNotificationEventRecord.eligible.is_(True),
            IntakeNotificationEventRecord.retry_count < IntakeNotificationEventRecord.max_retries,
        )
        if business_id is not None:
            stmt = stmt.where(IntakeNotificationEventRecord.business_id == business_id)

        eligible_events = list(self.db.scalars(stmt).all())
        retried = 0
        for ev in eligible_events:
            if ev.next_retry_at is not None and ev.next_retry_at > now:
                continue
            pref = self.notifications.get_preference(ev.business_id)
            if not pref.opted_in:
                # Respect opt-out on every delivery attempt
                ev.eligible = False
                continue
            already = self.db.scalar(
                select(IntakeNotificationEventRecord).where(
                    IntakeNotificationEventRecord.business_id == ev.business_id,
                    IntakeNotificationEventRecord.dossier_id == ev.dossier_id,
                    IntakeNotificationEventRecord.event_type == "USER_NOTIFIED",
                )
            )
            if already is not None:
                continue
            lang = pref.preferred_language if pref.preferred_language in _DOSSIER_READY_MESSAGES else "en-IN"
            msg = _DOSSIER_READY_MESSAGES[lang]
            try:
                self.notifications.record_event(
                    business_id=ev.business_id,
                    workflow_id=ev.workflow_id,
                    case_id=ev.case_id,
                    dossier_id=ev.dossier_id,
                    event_type="USER_NOTIFIED",
                    eligible=True,
                    delivered=True,
                    message_text=msg,
                    metadata={"channel": pref.preferred_channel, "language": lang, "retried": True},
                )
                ev.delivered = True
                retried += 1
            except Exception as exc:
                ev.retry_count += 1
                ev.last_error = str(exc)
                backoff = (30, 120, 300)
                delay_s = backoff[min(ev.retry_count - 1, len(backoff) - 1)]
                ev.next_retry_at = now + timedelta(seconds=delay_s)
                logger.warning("notification_retry_failed", event_id=ev.event_id, error=str(exc))
        if retried or eligible_events:
            self.db.flush()
        return retried

    def get_dossier_for_owner(
        self, *, business_id: str, workflow_id: str, explain: bool = False
    ) -> dict[str, Any]:
        """Retrieve Case Agent's approved dossier without altering its financial conclusions."""
        case = self.db.scalar(
            select(CaseAssessmentRecord)
            .where(
                CaseAssessmentRecord.business_id == business_id,
                CaseAssessmentRecord.workflow_id == workflow_id,
            )
            .order_by(desc(CaseAssessmentRecord.id))
        )
        if case is None:
            raise IntakeAgentError(f"No case assessment found for business '{business_id}'.")

        dossier = self.db.scalar(
            select(CaseDossierVersionRecord)
            .where(CaseDossierVersionRecord.case_id == case.case_id)
            .order_by(desc(CaseDossierVersionRecord.id))
        )
        if dossier is None:
            return {
                "ready": False,
                "case_id": case.case_id,
                "status": case.status,
                "message": "Your business assessment report is still being prepared.",
            }

        self.notifications.record_event(
            business_id=business_id,
            workflow_id=workflow_id,
            case_id=case.case_id,
            dossier_id=dossier.dossier_id,
            event_type="DOSSIER_ACCESSED",
            eligible=True,
            delivered=True,
        )
        if explain:
            self.notifications.record_event(
                business_id=business_id,
                workflow_id=workflow_id,
                case_id=case.case_id,
                dossier_id=dossier.dossier_id,
                event_type="EXPLANATION_REQUESTED",
                eligible=True,
                delivered=True,
            )

        return {
            "ready": True,
            "case_id": case.case_id,
            "dossier_id": dossier.dossier_id,
            "assessment_stage": dossier.assessment_stage,
            "graph_version": dossier.graph_version,
            "sections": dossier.sections_json,
            "summary_markdown": dossier.rendered_markdown if explain else None,
            "generated_at": dossier.generated_at.isoformat(),
        }
