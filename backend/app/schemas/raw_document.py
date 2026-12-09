"""Contract A: Provider-faithful RawDocumentUnderstanding schema for Sarvam Vision output."""

from datetime import datetime, timezone
from typing import Any
from pydantic import BaseModel, Field


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class RawTable(BaseModel):
    """Structured table extracted from a document page without financial schema assumptions."""

    table_id: str
    page_number: int = 1
    headers: list[str] = Field(default_factory=list)
    rows: list[list[str]] = Field(default_factory=list)
    caption: str | None = None


class RawVisualRegion(BaseModel):
    """Diagram, chart, stamp, signature, handwriting, or photo region."""

    region_id: str
    page_number: int = 1
    region_type: str = "unknown"  # table | diagram | chart | handwriting | stamp | signature | photo
    description: str = ""
    bbox_norm: list[float] | None = None


class RawDocumentSegment(BaseModel):
    """Logical document segment (e.g., one invoice or ledger section inside a multi-doc PDF)."""

    segment_id: str
    page_numbers: list[int] = Field(default_factory=list)
    detected_kind: str = "unknown"
    heading: str | None = None
    raw_text: str = ""


class RawDocumentUnderstanding(BaseModel):
    """Provider-faithful raw document understanding produced before Intake LLM interpretation."""

    document_id: str
    original_file_reference: str
    original_filename: str
    mime_type: str
    detected_language: str = "ta-IN"
    processing_provider: str = "sarvam_vision"
    processing_model: str = "sarvam-vision-v1"
    processing_operation: str = "PARSE"  # PARSE | EXTRACT
    raw_transcription: str = ""
    pages: dict[str, str] = Field(default_factory=dict)
    tables: list[RawTable] = Field(default_factory=list)
    visual_regions: list[RawVisualRegion] = Field(default_factory=list)
    document_segments: list[RawDocumentSegment] = Field(default_factory=list)
    processing_status: str = "completed"
    raw_response_reference: str | None = None
    processing_metadata: dict[str, Any] = Field(default_factory=dict)
    processed_at: datetime = Field(default_factory=_utcnow)
