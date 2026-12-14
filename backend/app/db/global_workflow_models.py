"""SQLAlchemy ORM model for GlobalWorkflowORM."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from sqlalchemy import JSON, DateTime, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class GlobalWorkflowORM(Base):
    __tablename__ = "global_workflows"

    global_workflow_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    request_id: Mapped[str] = mapped_column(String(128), nullable=False)
    business_id: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    initiating_actor: Mapped[str] = mapped_column(String(128), nullable=False)
    workflow_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    current_stage: Mapped[str] = mapped_column(String(64), nullable=False, default="INIT")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="CREATED", index=True)
    active_agent: Mapped[str | None] = mapped_column(String(64), nullable=True)

    evidence_workflow_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    verification_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    case_workflow_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    evidence_graph_version: Mapped[str | None] = mapped_column(String(64), nullable=True)
    verification_package_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    dossier_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    case_assessment_id: Mapped[str | None] = mapped_column(String(64), nullable=True)

    pending_clarification_ids_json: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    admin_review_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    pause_reason: Mapped[str | None] = mapped_column(String(256), nullable=True)
    resume_token: Mapped[str | None] = mapped_column(String(128), nullable=True)

    token_budget_limit: Mapped[int] = mapped_column(Integer, nullable=False, default=100000)
    tokens_used: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    execution_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    revision: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    idempotency_key: Mapped[str | None] = mapped_column(String(128), nullable=True, unique=True)
    failure_info_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
