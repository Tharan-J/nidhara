from pydantic_settings import BaseSettings, SettingsConfigDict
from typing import Optional


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    APP_NAME: str = "Nidhara Backend"
    APP_ENV: str = "development"
    LOG_LEVEL: str = "INFO"

    # Database
    DATABASE_URL: str = "postgresql://nidhara:nidhara_dev_password@localhost:5432/nidhara"

    # Gemini / LiteLLM
    GEMINI_API_KEY: Optional[str] = None
    GEMINI_API_KEY_GENERAL: Optional[str] = None
    GEMINI_API_KEY_VERIFICATION: Optional[str] = None
    GEMINI_MODEL: str = "gemini-3.5-flash-lite"
    GEMINI_TEMPERATURE: float = 0.1
    GEMINI_MAX_OUTPUT_TOKENS: int = 8192
    LITELLM_LOG: str = "INFO"

    # Sarvam AI
    SARVAM_API_KEY: Optional[str] = None
    SARVAM_BASE_URL: str = "https://api.sarvam.ai"
    SARVAM_STT_MODEL: str = "saaras:v4"
    SARVAM_STT_SYNC_MAX_SECONDS: float = 30.0
    SARVAM_TTS_MODEL: str = "bulbul:v4-flash"
    SARVAM_TTS_SPEAKER: str = "aparna_en_companion"
    SARVAM_TTS_MAX_CHARS: int = 2400
    SARVAM_VISION_MODEL: str = "sarvam-vision-v1"
    SARVAM_TIMEOUT_SECONDS: float = 30.0
    SARVAM_MAX_RETRIES: int = 2

    # Media & Seed
    MEDIA_DIR: str = "/app/media"
    SEED_CSV_PATH: str = "nidhara_scheme_seed_catalogue.csv"

    # Receivables constant
    RBI_BANK_RATE: float = 0.0675  # 6.75% current RBI bank rate

    # Admin Auth (must be configured via environment variables in production)
    ADMIN_AUTH_SECRET: Optional[str] = None
    ADMIN_LOGIN_EMAIL: Optional[str] = None
    ADMIN_PASSWORD: Optional[str] = None
    ADMIN_TOKEN_TTL_SECONDS: int = 43200  # 12 hours

    @property
    def effective_gemini_api_key(self) -> Optional[str]:
        return self.GEMINI_API_KEY or self.GEMINI_API_KEY_GENERAL


settings = Settings()
