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

    # Gemini LLM configuration
    gemini_api_key: str = Field(default="")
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
