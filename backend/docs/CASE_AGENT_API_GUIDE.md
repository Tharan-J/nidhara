# Nidhara Case Agent — Frontend API Integration Guide

- **Base URL (local)**: `http://localhost:8000` (or `http://localhost:8001` if overridden)
- **OpenAPI Docs**: `GET /docs` and `GET /openapi.json`

## Implemented Endpoints (`/api/v1/case`)

1. **`GET /api/v1/case/health`**
   - Returns `{ "status": "ok", "agent": "CASE_AGENT", "database_configured": bool, "gemini_configured": bool, "gemini_status": "CONFIGURED" | "UNCONFIGURED" }`.
2. **`POST /api/v1/case/assess`**
   - Body: `CaseAgentRequest` (`request_id`, `task_type`, optional `business_profile`, `financial_evidence`, `verification_output`, `source_urls`).
   - Returns `{ "workflow_id", "execution_id", "status", "tool_results", "llm_call_count" }`.
3. **`POST /api/v1/case/conversational`**
   - Body: `{ "query": string, "business_id"?: string, "conversation_id"?: string, "preferred_language": "en" }`.
   - Returns `UNCONFIGURED` when `GEMINI_API_KEY` is not set.
4. **`GET /api/v1/case/schemes`**
   - Returns `{ "schemes": [...] }` (excludes `UNVERIFIED_FIXTURE` records in live mode).
5. **`POST /api/v1/case/what-if`**
   - Body: `{ "scheme_id": string, "baseline_context": object, "assumptions": object }`.
   - Non-mutating hypothetical evaluation; rejects protected fields (`verification.*`, `evidence_tier`, `scheme.*`, `user_id`, `business_id`).
