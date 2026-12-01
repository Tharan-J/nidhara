"""API request and response schemas for /api/v1 endpoints."""

from datetime import datetime
from typing import Any
from pydantic import BaseModel, Field

from app.schemas.intake import IntakePackage


class SubmitIntakeRequest(BaseModel):
    """Request payload to start Evidence Agent processing for an IntakePackage."""

    intake_package: IntakePackage


class ResumeClarificationRequest(BaseModel):
    """Request payload to resume Evidence Agent after Intake Agent collects owner clarification."""

    owner_response: str = Field(..., min_length=1)
    responded_at: datetime | None = None
    provenance: dict[str, Any] = Field(default_factory=dict)


class EvidenceRunStatusResponse(BaseModel):
    """Status and execution trace summary for an Evidence Agent run."""

    workflow_id: str
    business_id: str
    status: str
    graph_version: str | None = None
    iterations: int
    tool_calls_count: int
    pending_clarification_id: str | None = None
    error_message: str | None = None
    verification_package: dict[str, Any] | None = None
    tool_traces: list[dict[str, Any]] = Field(default_factory=list)
    token_usage: dict[str, int] = Field(default_factory=dict)
    created_at: datetime
    updated_at: datetime


class GraphConstructionResponse(BaseModel):
    """Graph construction results for a business."""

    business_id: str
    graph_version: str | None = None
    nodes: list[dict[str, Any]] = Field(default_factory=list)
    relationships: list[dict[str, Any]] = Field(default_factory=list)


class UnresolvedRelationshipsResponse(BaseModel):
    """Unresolved or contradicted relationships for a business."""

    business_id: str
    graph_version: str | None = None
    unresolved_relationships: list[dict[str, Any]] = Field(default_factory=list)


class GraphVersionsResponse(BaseModel):
    """Graph version history for a business."""

    business_id: str
    versions: list[dict[str, Any]] = Field(default_factory=list)


class HealthResponse(BaseModel):
    """Service health status."""

    status: str
    postgres: str
    neo4j: str
