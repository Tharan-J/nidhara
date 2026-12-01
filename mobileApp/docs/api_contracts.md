# NIDHARA Backend API Contracts (Proposed)

> **Important Status Notice:** These contracts document the proposed FastAPI + LangGraph + Sarvam AI backend integration boundary. None of these endpoints are assumed live in the current client build; when `NIDHARA_API_BASE_URL` is unset or `NIDHARA_DEMO_MODE=true` (default), the Flutter client routes calls to clearly labeled demo/mock repositories.

## Common Headers & Security

- `Authorization: Bearer <access_token>` (stored in `flutter_secure_storage`)
- `X-Idempotency-Key: <uuid-v4>` (required on financial ledger writes & uploads)
- `Accept-Language: ta | en | hi | te | kn | ml | mr`
- **Secrets Policy:** Sarvam LLM, Sarvam Saaras ASR, Sarvam Bulbul TTS, PaddleOCR-VL, PostgreSQL, and Qdrant credentials remain strictly on the backend.

---

## 1. Authentication
- `POST /api/v1/auth/otp/request` -> `{ "mobile": "9876543210" }` -> `{ "challenge_id": "...", "expires_in_sec": 180 }`
- `POST /api/v1/auth/otp/verify` -> `{ "challenge_id": "...", "otp": "123456" }` -> `{ "access_token": "...", "refresh_token": "..." }`

## 2. Business Profile
- `GET /api/v1/business/profile` -> `BusinessProfileDto`
- `PUT /api/v1/business/profile` -> `BusinessProfileDto`

## 3. Voice Sessions & Speech (Sarvam AI Backend Proxy)
- `POST /api/v1/voice/transcribe` (multipart audio + `language_code`) -> `{ "transcript": "...", "confidence": 0.94, "provider": "sarvam_saaras" }`
- `POST /api/v1/voice/turn` -> `{ "utterance": "...", "language_code": "ta" }` ->
  ```json
  {
    "assistant_reply": "...",
    "action_type": "createSaleDraft",
    "action_title": "Confirm Sale Draft (₹5,000)",
    "requires_confirmation": true,
    "target_route": null,
    "payload": { "amount_inr": 5000, "category": "cashSale" }
  }
  ```
- `POST /api/v1/voice/synthesize` -> `{ "text": "...", "language_code": "ta" }` -> audio stream (`audio/wav`)

## 4. Daily Sales & Expenses
- `GET /api/v1/ledger/entries` -> `{ "entries": [...] }`
- `POST /api/v1/ledger/entries` (requires `X-Idempotency-Key`) -> `{ "entry": {...}, "evidence_tier": "T4" }`

## 5. Documents & OCR (PaddleOCR-VL)
- `POST /api/v1/documents/upload` (multipart PDF/JPG/PNG, max 10 MB, `X-Idempotency-Key`) -> `{ "document_id": "...", "ocr_fields": {...}, "verification_state": "self_reported_pending" }`
- `POST /api/v1/documents/{id}/confirm-ocr` -> `{ "vendor_or_party": "...", "amount_inr": 10500, "document_date": "...", "invoice_reference": "..." }`
- `DELETE /api/v1/documents/{id}` (respects retention lock)

## 6. Financial Evidence, Graph & Income Floor
- `GET /api/v1/evidence/summary` -> `{ "declared_revenue_inr": 80000, "supported_revenue_floor_inr": 25000, "under_review_inr": 18000, "unsupported_inr": 22000, "excluded_non_business_inr": 15000, "estimated_cash_activity_range": [32000, 45000], "records": [...] }`
- `GET /api/v1/evidence/graph` -> `{ "nodes": [...], "edges": [...] }`
- `GET /api/v1/evidence/income-floor` -> deterministic calculation proof (`calculation_version`, `calculated_at`, `accepted_records`, `excluded_reasons`, `assumptions`)

## 7. Schemes & Credit Journey
- `GET /api/v1/schemes/matches` -> official-source-backed scheme match list (MUDRA, PMEGP, Stand-Up India, CGTMSE)
- `GET /api/v1/journey/status` -> 5-stage readiness state (`Profile & consent`, `Document collection`, `Evidence reconstruction`, `Income assessment`, `Final dossier`)

## 8. Consent, Dossier, Approval & Agent Events
- `GET /api/v1/consent` / `PUT /api/v1/consent`
- `GET /api/v1/dossier/preview` & `GET /api/v1/dossier/export.pdf`
- `POST /api/v1/dossier/approve-preparation` (requires explicit confirmation flags; does NOT auto-submit to lenders)
- `GET /api/v1/agents/events` (SSE or polling for Intake, Evidence, Verification, Case Agent updates)
