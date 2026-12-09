"""Opt-in notification preference and dossier event persistence."""

from typing import Any
import uuid
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import IntakeNotificationEventRecord, IntakeNotificationPreferenceRecord


class IntakeNotificationService:
    """Manages explicit owner notification opt-in preferences and notification event logs."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def get_preference(self, business_id: str) -> IntakeNotificationPreferenceRecord:
        pref = self.db.scalar(
            select(IntakeNotificationPreferenceRecord).where(
                IntakeNotificationPreferenceRecord.business_id == business_id
            )
        )
        if pref is None:
            # Explicit opt-in default: opted_in=False (never assume consent)
            pref = IntakeNotificationPreferenceRecord(
                business_id=business_id,
                opted_in=False,
                preferred_channel="IN_APP_VOICE",
                preferred_language="ta-IN",
            )
            self.db.add(pref)
            self.db.flush()
        return pref

    def set_preference(
        self,
        *,
        business_id: str,
        opted_in: bool,
        preferred_channel: str = "IN_APP_VOICE",
        preferred_language: str = "ta-IN",
    ) -> IntakeNotificationPreferenceRecord:
        pref = self.get_preference(business_id)
        pref.opted_in = opted_in
        pref.preferred_channel = preferred_channel
        pref.preferred_language = preferred_language
        self.db.flush()
        return pref

    def record_event(
        self,
        *,
        business_id: str,
        workflow_id: str,
        event_type: str,
        case_id: str | None = None,
        dossier_id: str | None = None,
        clarification_id: str | None = None,
        eligible: bool = False,
        delivered: bool = False,
        message_text: str = "",
        metadata: dict[str, Any] | None = None,
    ) -> IntakeNotificationEventRecord:
        evt = IntakeNotificationEventRecord(
            event_id=f"nevt_{uuid.uuid4().hex[:12]}",
            business_id=business_id,
            workflow_id=workflow_id,
            case_id=case_id,
            dossier_id=dossier_id,
            clarification_id=clarification_id,
            event_type=event_type,
            eligible=eligible,
            delivered=delivered,
            message_text=message_text,
            metadata_json=metadata or {},
        )
        self.db.add(evt)
        self.db.flush()
        return evt

    def list_events(self, *, business_id: str) -> list[IntakeNotificationEventRecord]:
        return list(
            self.db.scalars(
                select(IntakeNotificationEventRecord)
                .where(IntakeNotificationEventRecord.business_id == business_id)
                .order_by(IntakeNotificationEventRecord.id)
            ).all()
        )
