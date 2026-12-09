"""Configuration for the standalone Nidhara Streamlit testing frontend."""

from dataclasses import dataclass
import os
from pathlib import Path
from dotenv import load_dotenv

# Load .env from testing_frontend/ if present, without touching backend/.env
_FRONTEND_DIR = Path(__file__).resolve().parent
load_dotenv(_FRONTEND_DIR / ".env", override=False)


# Exact 13 profile domains from backend app/services/intake/profile_service.py
PROFILE_DOMAINS: tuple[tuple[str, str], ...] = (
    ("owner_identity", "1. Owner Identity"),
    ("business_identity", "2. Business Identity"),
    ("business_location", "3. Business Location"),
    ("business_operations", "4. Business Operations"),
    ("products_services", "5. Products & Services"),
    ("revenue", "6. Revenue"),
    ("expenses", "7. Expenses"),
    ("assets_liabilities", "8. Assets & Liabilities"),
    ("existing_loans", "9. Existing Loans"),
    ("employees_workforce", "10. Employees & Workforce"),
    ("business_history", "11. Business History"),
    ("credit_requirements", "12. Credit Requirements"),
    ("documents_evidence", "13. Documents & Evidence"),
)

# Exact document formats accepted by backend SarvamVisionExtractionAdapter
SUPPORTED_UPLOAD_EXTENSIONS: tuple[str, ...] = (
    "pdf",
    "jpg",
    "jpeg",
    "png",
    "tif",
    "tiff",
    "zip",
)

MIME_BY_EXTENSION: dict[str, str] = {
    "pdf": "application/pdf",
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "png": "image/png",
    "tif": "image/tiff",
    "tiff": "image/tiff",
    "zip": "application/zip",
}

DOCUMENT_CATEGORIES: tuple[str, ...] = (
    "AUTO",
    "INVOICE",
    "BANK_STATEMENT",
    "LEDGER",
    "RECEIPT",
    "PURCHASE_RECORD",
    "ASSET_PHOTO",
    "OTHER",
)

SUPPORTED_LANGUAGES: tuple[tuple[str, str], ...] = (
    ("ta-IN", "Tamil (ta-IN)"),
    ("en-IN", "English - India (en-IN)"),
)


@dataclass(frozen=True)
class FrontendConfig:
    """Runtime configuration loaded from environment variables."""

    backend_url: str
    subject_id: str
    role: str
    business_ids: str
    timeout_seconds: int


def get_config() -> FrontendConfig:
    """Return current frontend configuration from environment variables."""
    raw_url = os.getenv("NIDHARA_BACKEND_URL", "http://127.0.0.1:8000").strip()
    return FrontendConfig(
        backend_url=raw_url.rstrip("/"),
        subject_id=os.getenv("NIDHARA_SUBJECT_ID", "local-dev").strip() or "local-dev",
        role=os.getenv("NIDHARA_ROLE", "admin").strip() or "admin",
        business_ids=os.getenv("NIDHARA_BUSINESS_IDS", "").strip(),
        timeout_seconds=max(5, int(os.getenv("NIDHARA_API_TIMEOUT", "60"))),
    )
