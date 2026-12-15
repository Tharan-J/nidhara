"""Durable PostgreSQL-backed background worker for Intake Document OCR extraction."""

from datetime import datetime, timedelta, timezone
import signal
import socket
import threading
import time
import uuid
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import ConfigurationError, DocumentExtractionError
from app.core.logging import configure_logging, get_logger
from app.db.models import IntakeDocumentJobRecord, IntakeDocumentRecord
from app.db.session import SessionLocal
from app.orchestrator.task_coordinator import INTAKE_WORKER_TASK_TYPES, TaskCoordinatorService
from app.services.intake.document_service import DocumentExtractionProvider, IntakeDocumentService
from app.services.intake.event_handler import IntakeEventHandler

logger = get_logger(__name__)

_RETRY_BACKOFF_SECONDS = (30, 120, 300)
_STALE_LEASE_SECONDS = 90
_HEARTBEAT_INTERVAL_SECONDS = 15


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def claim_next_document_job(db: Session, *, worker_id: str) -> IntakeDocumentJobRecord | None:
    """Atomically claim one eligible PENDING/RETRY_WAIT OCR job using FOR UPDATE SKIP LOCKED."""
    now = _utcnow()
    stmt = (
        select(IntakeDocumentJobRecord)
        .where(
            IntakeDocumentJobRecord.status.in_(["PENDING", "RETRY_WAIT"]),
            IntakeDocumentJobRecord.next_run_at <= now,
        )
        .order_by(IntakeDocumentJobRecord.created_at.asc())
        .limit(1)
        .with_for_update(skip_locked=True)
    )
    job = db.scalar(stmt)
    if job is None:
        return None
    job.status = "CLAIMED"
    job.locked_by = worker_id
    job.locked_at = now
    job.heartbeat_at = now
    db.commit()
    return job


def recover_stale_document_jobs(db: Session, *, stale_seconds: int = _STALE_LEASE_SECONDS) -> int:
    """Reclaim orphaned CLAIMED/RUNNING OCR jobs whose heartbeat expired."""
    cutoff = _utcnow() - timedelta(seconds=stale_seconds)
    stale_jobs = list(
        db.scalars(
            select(IntakeDocumentJobRecord).where(
                IntakeDocumentJobRecord.status.in_(["CLAIMED", "RUNNING"]),
                IntakeDocumentJobRecord.heartbeat_at < cutoff,
            )
        )
    )
    recovered = 0
    for job in stale_jobs:
        job.attempt_count += 1
        job.locked_by = None
        job.locked_at = None
        if job.attempt_count >= job.max_attempts:
            job.status = "DEAD_LETTER"
            job.error_message = "Exceeded max_attempts after stale heartbeat recovery."
            doc = db.scalar(
                select(IntakeDocumentRecord).where(IntakeDocumentRecord.document_id == job.document_id)
            )
            if doc:
                doc.ocr_status = "FAILED"
                doc.extraction_error = job.error_message
        else:
            job.status = "RETRY_WAIT"
            job.next_run_at = _utcnow() + timedelta(
                seconds=_RETRY_BACKOFF_SECONDS[min(job.attempt_count - 1, 2)]
            )
        recovered += 1
    if recovered:
        db.commit()
    return recovered


def _is_non_retryable_document_error(exc: Exception) -> bool:
    """Classify permanent OCR errors (missing credentials, quota/auth/4xx) that should not be retried."""
    if isinstance(exc, ConfigurationError):
        return True
    if isinstance(exc, DocumentExtractionError) and not exc.retryable:
        return True
    return False


def process_single_document_job(
    db: Session,
    job: IntakeDocumentJobRecord,
    *,
    extractor: DocumentExtractionProvider | None = None,
    storage: object | None = None,
) -> None:
    """Execute one claimed IntakeDocumentJob with heartbeat and retry/dead-letter handling."""
    stop_hb = threading.Event()

    def _heartbeat_loop() -> None:
        while not stop_hb.wait(_HEARTBEAT_INTERVAL_SECONDS):
            hb_db = SessionLocal()
            try:
                j = hb_db.scalar(
                    select(IntakeDocumentJobRecord).where(IntakeDocumentJobRecord.job_id == job.job_id)
                )
                if j and j.status in {"CLAIMED", "RUNNING"}:
                    j.heartbeat_at = _utcnow()
                    hb_db.commit()
            except Exception:
                hb_db.rollback()
            finally:
                hb_db.close()

    hb_thread = threading.Thread(target=_heartbeat_loop, daemon=True)
    hb_thread.start()

    try:
        job.status = "RUNNING"
        job.heartbeat_at = _utcnow()
        db.commit()

        svc = IntakeDocumentService(db, extractor=extractor, storage=storage)  # type: ignore[arg-type]
        svc.process_document_ocr(job.document_id)
        job.status = "SUCCEEDED"
        job.locked_by = None
        job.error_message = None
        db.commit()
    except Exception as exc:
        db.rollback()
        j = db.scalar(select(IntakeDocumentJobRecord).where(IntakeDocumentJobRecord.job_id == job.job_id))
        if j:
            j.attempt_count += 1
            j.locked_by = None
            j.locked_at = None
            j.error_message = str(exc)
            non_retryable = _is_non_retryable_document_error(exc)
            if non_retryable or j.attempt_count >= j.max_attempts:
                j.status = "DEAD_LETTER"
                doc = db.scalar(
                    select(IntakeDocumentRecord).where(
                        IntakeDocumentRecord.document_id == j.document_id
                    )
                )
                if doc:
                    doc.ocr_status = "FAILED"
                    doc.extraction_error = str(exc)
            else:
                j.status = "RETRY_WAIT"
                delay = _RETRY_BACKOFF_SECONDS[min(j.attempt_count - 1, len(_RETRY_BACKOFF_SECONDS) - 1)]
                j.next_run_at = _utcnow() + timedelta(seconds=delay)
            db.commit()
        logger.error(
            "intake_ocr_job_failed",
            job_id=job.job_id,
            retryable=not _is_non_retryable_document_error(exc),
            error=str(exc),
        )
    finally:
        stop_hb.set()
        hb_thread.join(timeout=2.0)


def _expire_stale_clarifications(db: Session) -> int:
    """Mark overdue PENDING/PRESENTED clarifications as EXPIRED_OR_CANCELLED (not resolved)."""
    from app.db.models import ClarificationRequestRecord

    now = _utcnow()
    rows = list(
        db.scalars(
            select(ClarificationRequestRecord).where(
                ClarificationRequestRecord.status.in_(["PENDING", "PRESENTED"]),
                ClarificationRequestRecord.expires_at.is_not(None),
                ClarificationRequestRecord.expires_at <= now,
            )
        ).all()
    )
    for rec in rows:
        rec.status = "EXPIRED_OR_CANCELLED"
    if rows:
        db.commit()
    return len(rows)


def run_worker_loop() -> None:
    """Main blocking Intake OCR worker loop with SIGTERM/SIGINT graceful shutdown."""
    configure_logging("INFO")
    worker_id = f"{socket.gethostname()}-{uuid.uuid4().hex[:8]}"
    shutdown_event = threading.Event()

    def _handle_signal(signum: int, _frame: object) -> None:
        logger.info("intake_worker_shutdown_signal", signal=signum, worker_id=worker_id)
        shutdown_event.set()

    signal.signal(signal.SIGTERM, _handle_signal)
    signal.signal(signal.SIGINT, _handle_signal)

    logger.info("intake_worker_started", worker_id=worker_id)
    last_sweep = 0.0

    while not shutdown_event.is_set():
        db = SessionLocal()
        try:
            now_mono = time.monotonic()
            if now_mono - last_sweep >= 30.0:
                recover_stale_document_jobs(db)
                TaskCoordinatorService(db).recover_stale_tasks()
                _expire_stale_clarifications(db)
                retried_notifs = IntakeEventHandler(db).retry_pending_notifications()
                if retried_notifs:
                    db.commit()
                last_sweep = now_mono

            job = claim_next_document_job(db, worker_id=worker_id)
            if job is not None:
                process_single_document_job(db, job)
                continue

            coord = TaskCoordinatorService(db)
            agent_task = coord.claim_next_task(
                worker_id=worker_id, task_types=INTAKE_WORKER_TASK_TYPES
            )
            if agent_task is not None:
                try:
                    coord.execute_task(agent_task)
                except Exception:
                    pass
                continue
        finally:
            db.close()
        shutdown_event.wait(2.0)

    logger.info("intake_worker_stopped", worker_id=worker_id)


if __name__ == "__main__":
    run_worker_loop()
