"""Application configuration loaded from environment variables."""

from functools import lru_cache
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed application settings."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = Field(default="Nidhara Evidence Backend")
    app_env: str = Field(default="development")
    log_level: str = Field(default="INFO")
    auth_mode: str = Field(default="disabled")

    # Gemini LLM configuration (general workload + dedicated Bravest verification workload)
    gemini_api_key: str = Field(default="")
    gemini_api_key_general: str = Field(default="")
    gemini_api_key_verification: str = Field(default="")
    gemini_model: str = Field(default="gemini-3.5-flash-lite")
    gemini_temperature: float = Field(default=0.1, ge=0.0, le=2.0)
    gemini_max_output_tokens: int = Field(default=8192, ge=256)
    gemini_max_requests_per_minute: int = Field(default=10, ge=1, le=120)
    gemini_min_request_interval_seconds: float = Field(default=6.0, ge=0.0, le=60.0)
    gemini_max_retries: int = Field(default=4, ge=0, le=10)
    gemini_max_retry_delay_seconds: float = Field(default=60.0, ge=1.0, le=300.0)
    gemini_retry_jitter: bool = Field(default=True)
    gemini_request_timeout_seconds: float = Field(default=45.0, ge=1.0, le=300.0)

    # Evidence Agent execution bounds
    evidence_agent_max_iterations: int = Field(default=40, ge=1, le=200)
    evidence_agent_max_tool_calls: int = Field(default=350, ge=1, le=1000)
    evidence_agent_tool_timeout_seconds: int = Field(default=30, ge=1, le=300)
    evidence_agent_execution_timeout_seconds: float = Field(default=180.0, ge=5.0, le=1200.0)

    # Verification Agent execution bounds
    verification_agent_max_iterations: int = Field(default=25, ge=1, le=200)
    verification_agent_max_thread_iterations: int = Field(default=15, ge=1, le=100)
    verification_agent_max_tool_calls: int = Field(default=150, ge=1, le=500)
    verification_agent_tool_timeout_seconds: int = Field(default=30, ge=1, le=300)
    verification_agent_execution_timeout_seconds: float = Field(default=600.0, ge=5.0, le=1800.0)
    verification_agent_max_parallel_threads: int = Field(default=1, ge=1, le=10)
    verification_agent_graph_traversal_limit: int = Field(default=50, ge=5, le=200)

    # Case Agent execution bounds
    case_agent_execution_timeout_seconds: int = Field(default=120, ge=5, le=600)
    case_agent_tool_timeout_seconds: int = Field(default=30, ge=1, le=300)

    # Intake Agent execution bounds & storage
    intake_agent_max_iterations: int = Field(default=12, ge=1, le=50)
    intake_agent_max_tool_calls: int = Field(default=30, ge=1, le=200)
    intake_agent_tool_timeout_seconds: int = Field(default=20, ge=1, le=120)
    intake_agent_execution_timeout_seconds: float = Field(default=60.0, ge=5.0, le=300.0)
    intake_storage_dir: str = Field(default="./storage/intake_documents")
    intake_max_upload_bytes: int = Field(default=15 * 1024 * 1024, ge=1024)

    # Workflow repair policies (provisional configurable prototype defaults)
    materiality_amount_threshold_pct: float = Field(default=10.0, ge=0.0, le=100.0)
    clarification_default_ttl_hours: int = Field(default=168, ge=1, le=8760)
    clarification_high_materiality_ttl_hours: int = Field(default=72, ge=1, le=8760)
    auto_handoff_on_readiness: bool = Field(default=True)

    # Sarvam AI (STT, TTS, Vision OCR / Document AI)
    sarvam_api_key: str = Field(default="")
    sarvam_base_url: str = Field(default="https://api.sarvam.ai")
    sarvam_stt_model: str = Field(default="saaras:v4")
    sarvam_stt_sync_max_seconds: float = Field(default=30.0, ge=1.0, le=30.0)
    sarvam_tts_model: str = Field(default="bulbul:v4-flash")
    sarvam_tts_speaker: str = Field(default="aparna_en_companion")
    sarvam_tts_max_chars: int = Field(default=2400, ge=100, le=2500)
    sarvam_vision_model: str = Field(default="sarvam-vision-v1")
    sarvam_doc_ai_poll_interval_seconds: float = Field(default=2.0, ge=0.0, le=30.0)
    sarvam_doc_ai_max_poll_attempts: int = Field(default=30, ge=1, le=120)
    sarvam_timeout_seconds: float = Field(default=30.0, ge=1.0, le=180.0)
    sarvam_max_retries: int = Field(default=2, ge=0, le=5)

    # PostgreSQL
    database_url: str = Field(
        default="postgresql+psycopg://nidhara:nidhara@localhost:5432/nidhara_evidence"
    )

    # Neo4j Community Edition
    neo4j_uri: str = Field(default="bolt://localhost:7687")
    neo4j_user: str = Field(default="neo4j")
    neo4j_password: str = Field(default="nidhara_neo4j_password")
    neo4j_database: str = Field(default="neo4j")
    neo4j_query_timeout_seconds: float = Field(default=15.0, ge=1.0, le=300.0)


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings."""
    return Settings()
