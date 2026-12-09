"""Durable PostgreSQL-backed background worker for Case Agent assessments."""

from datetime import datetime, timedelta, timezone
import signal
import socket
import threading
import time
import uuid
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.logging import configure_logging, get_logger
from app.db.models import CaseAssessmentJobRecord, CaseAssessmentRecord
from app.db.session import SessionLocal
from app.graph.client import Neo4jClient
from app.graph.read_only import ReadOnlyEvidenceGraphReader
from app.orchestrator.task_coordinator import SPECIALIST_WORKER_TASK_TYPES, TaskCoordinatorService
from app.services.appraisal.assessment_engine import CaseAppraisalService

logger = get_logger(__name__)

_RETRY_BACKOFF_SECONDS = (30, 120, 300)
_STALE_LEASE_SECONDS = 90
_HEARTBEAT_INTERVAL_SECONDS = 15


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def claim_next_job(db: Session, *, worker_id: str) -> CaseAssessmentJobRecord | None:
    """Atomically claim one eligible PENDING/RETRY_WAIT job using FOR UPDATE SKIP LOCKED."""
    now = _utcnow()
    stmt = (
        select(CaseAssessmentJobRecord)
        .where(
            CaseAssessmentJobRecord.status.in_(["PENDING", "RETRY_WAIT"]),
            CaseAssessmentJobRecord.next_run_at <= now,
        )
        .order_by(CaseAssessmentJobRecord.created_at.asc())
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


def recover_stale_jobs(db: Session, *, stale_seconds: int = _STALE_LEASE_SECONDS) -> int:
    """Reclaim orphaned CLAIMED/RUNNING jobs whose heartbeat expired."""
    cutoff = _utcnow() - timedelta(seconds=stale_seconds)
    stale_jobs = list(
        db.scalars(
            select(CaseAssessmentJobRecord).where(
                CaseAssessmentJobRecord.status.in_(["CLAIMED", "RUNNING"]),
                CaseAssessmentJobRecord.heartbeat_at < cutoff,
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
            case = db.scalar(select(CaseAssessmentRecord).where(CaseAssessmentRecord.case_id == job.case_id))
            if case:
                case.status = "FAILED"
                case.error_message = job.error_message
        else:
            job.status = "RETRY_WAIT"
            job.next_run_at = _utcnow() + timedelta(seconds=_RETRY_BACKOFF_SECONDS[min(job.attempt_count - 1, 2)])
        recovered += 1
    if recovered:
        db.commit()
    return recovered


def process_single_job(
    db: Session,
    neo4j_client: Neo4jClient,
    job: CaseAssessmentJobRecord,
) -> None:
    """Execute one claimed CaseAssessmentJob with heartbeat and retry/dead-letter handling."""
    stop_hb = threading.Event()

    def _heartbeat_loop() -> None:
        while not stop_hb.wait(_HEARTBEAT_INTERVAL_SECONDS):
            hb_db = SessionLocal()
            try:
                j = hb_db.scalar(
                    select(CaseAssessmentJobRecord).where(CaseAssessmentJobRecord.job_id == job.job_id)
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
        case = db.scalar(select(CaseAssessmentRecord).where(CaseAssessmentRecord.case_id == job.case_id))
        if case:
            case.status = "RUNNING"
        db.commit()

        reader = ReadOnlyEvidenceGraphReader(neo4j_client)
        from app.orchestrator.case_orchestrator import CaseOrchestrator

        orch = CaseOrchestrator(db, graph_reader=reader, neo4j_client=neo4j_client)
        if case is None:
            raise RuntimeError(f"CaseAssessmentRecord '{job.case_id}' not found.")
        if job.job_type == "INITIAL":
            orch.execute_initial_assessment(
                case=case,
                graph_version=job.target_graph_version or "",
                applicable_channels=job.applicable_channels_json or None,
                idempotency_key=job.idempotency_key,
            )
        else:
            orch.execute_reassessment(
                case=case,
                verification_id=job.verification_id,
                target_graph_version=job.target_graph_version,
                applicable_channels=job.applicable_channels_json or None,
                idempotency_key=job.idempotency_key,
            )
        job.status = "SUCCEEDED"
        job.locked_by = None
        job.error_message = None
        db.commit()
    except Exception as exc:
        db.rollback()
        j = db.scalar(select(CaseAssessmentJobRecord).where(CaseAssessmentJobRecord.job_id == job.job_id))
        if j:
            j.attempt_count += 1
            j.locked_by = None
            j.locked_at = None
            j.error_message = str(exc)
            if j.attempt_count >= j.max_attempts:
                j.status = "DEAD_LETTER"
                c = db.scalar(select(CaseAssessmentRecord).where(CaseAssessmentRecord.case_id == j.case_id))
                if c:
                    c.status = "FAILED"
                    c.error_message = str(exc)
            else:
                j.status = "RETRY_WAIT"
                delay = _RETRY_BACKOFF_SECONDS[min(j.attempt_count - 1, len(_RETRY_BACKOFF_SECONDS) - 1)]
                j.next_run_at = _utcnow() + timedelta(seconds=delay)
            db.commit()
        logger.error("case_job_failed", job_id=job.job_id, error=str(exc))
    finally:
        stop_hb.set()
        hb_thread.join(timeout=2.0)


def run_worker_loop() -> None:
    """Main blocking worker loop with SIGTERM/SIGINT graceful shutdown."""
    configure_logging("INFO")
    worker_id = f"{socket.gethostname()}-{uuid.uuid4().hex[:8]}"
    shutdown_event = threading.Event()

    def _handle_signal(signum: int, _frame: object) -> None:
        logger.info("case_worker_shutdown_signal", signal=signum, worker_id=worker_id)
        shutdown_event.set()

    signal.signal(signal.SIGTERM, _handle_signal)
    signal.signal(signal.SIGINT, _handle_signal)

    neo4j_client = Neo4jClient()
    logger.info("case_worker_started", worker_id=worker_id)
    last_sweep = 0.0

    try:
        while not shutdown_event.is_set():
            db = SessionLocal()
            try:
                now_mono = time.monotonic()
                if now_mono - last_sweep >= 30.0:
                    recover_stale_jobs(db)
                    TaskCoordinatorService(db, neo4j_client=neo4j_client).recover_stale_tasks()
                    last_sweep = now_mono

                job = claim_next_job(db, worker_id=worker_id)
                if job is not None:
                    process_single_job(db, neo4j_client, job)
                    continue

                coord = TaskCoordinatorService(db, neo4j_client=neo4j_client)
                agent_task = coord.claim_next_task(
                    worker_id=worker_id, task_types=SPECIALIST_WORKER_TASK_TYPES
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
    finally:
        neo4j_client.close()
        logger.info("case_worker_stopped", worker_id=worker_id)


if __name__ == "__main__":
    run_worker_loop()
