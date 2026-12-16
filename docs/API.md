# Nidhara API Reference

FastAPI serves interactive OpenAPI documentation at `/docs` (Swagger UI) and `/redoc` when the backend is running.

- **Public / User APIs**: Defined in `backend/app/api/routes.py`
- **Admin & Auth APIs**: Defined in `backend/app/api/admin_routes.py` (all `/api/v1/admin/*` and `/api/admin/*` endpoints require a valid Bearer token from `POST /api/v1/auth/login`)

---

## 1. Health & Schemes

| Method | Path | Description |
|---|---|---|
| `GET` | `/health` | Basic backend health check (`{"status": "ok"}`) |
| `GET` | `/schemes` | List seeded credit schemes from PostgreSQL |

## 2. Business Profile & Onboarding

| Method | Path | Description |
|---|---|---|
| `POST` | `/business` | Create or retrieve a persistent business & `user_id` |
| `GET` | `/business/{user_id}` | Fetch persisted owner and business profile |
| `PATCH` | `/business/{user_id}` | Update business or owner profile fields |

## 3. Collection Checklist & Document Upload

| Method | Path | Description |
|---|---|---|
| `GET` | `/checklist/{user_id}` | Retrieve onboarding & document collection checklist (`GET /collection/{user_id}` alias) |
| `PATCH` | `/checklist/{user_id}` | Update checklist fields |
| `POST` | `/documents/upload` | Upload PDF/JPG/PNG document, classify via LLM/Vision, extract structured data (deferred processing) |
| `GET` | `/documents/{user_id}` | List uploaded documents with classification & extraction status |
| `POST` | `/collection/{user_id}/complete` | Trigger LangGraph business-processing workflow (`POST /collection/{user_id}/process` alias) |

## 4. Conversation, Voice & Media Ingestion (Intake Agent Gateway)

| Method | Path | Description |
|---|---|---|
| `POST` | `/conversations/message` | Start a conversation or send a turn to the Intake Agent |
| `POST` | `/conversations/{conversation_id}/message` | Continue an existing conversation session |
| `GET` | `/conversations/{conversation_id}` | Retrieve conversation metadata and turn history |
| `POST` | `/ingest/voice` | Upload voice audio (Sarvam STT → Intake Agent → optional Sarvam TTS) |
| `POST` | `/ingest/photo` | Upload photo/document through Intake Agent |
| `POST` | `/ingest/text` | Send text input through Intake Agent |

## 5. Clarifications

| Method | Path | Description |
|---|---|---|
| `GET` | `/clarifications/pending/{user_id}` | List pending clarification questions for the user |
| `POST` | `/clarifications/{exchange_id}/answer` | Submit text/voice/document clarification answer and resume paused workflow |

## 6. Business Intelligence & Insights

| Method | Path | Description |
|---|---|---|
| `GET` | `/bi/{user_id}` | Full deterministic BI summary (revenue, expenses, profit, cash flow, receivables, charts, provenance) |
| `GET` | `/bi/{user_id}/revenue` | Revenue totals, period breakdown, customer/product breakdown |
| `GET` | `/bi/{user_id}/expenses` | Expense totals, category & supplier breakdown, recurring expenses |
| `GET` | `/bi/{user_id}/profit` | Estimated vs. verified profit, cash inflows/outflows, missing-data warnings |
| `GET` | `/bi/{user_id}/receivables` | Outstanding receivables, overdue amounts, ageing buckets |
| `GET` | `/bi/{user_id}/charts` | Deterministic chart payloads aligned with BI totals |
| `GET` | `/insight/weekly/{user_id}` | Weekly business insight summary |

## 7. Receivables

| Method | Path | Description |
|---|---|---|
| `GET` | `/receivables/{user_id}` | List receivables and overdue status |
| `POST` | `/receivables/{receivable_id}/send-reminder` | Record/trigger a payment reminder action |
| `POST` | `/receivables/{receivable_id}/file-samadhaan` | Prepare/record MSME Samadhaan filing action |

## 8. Loan Suitability (LSP) & Dossier PDF

| Method | Path | Description |
|---|---|---|
| `POST` | `/lsp/query` | Run LSP loan purpose, financial prudence, and scheme eligibility assessment |
| `POST` | `/dossier/{user_id}/generate` | Explicitly generate a versioned lender-friendly PDF dossier |
| `GET` | `/dossiers/{user_id}` | List all dossier versions for `user_id` |
| `GET` | `/dossiers/{user_id}/{dossier_id}/status` | Retrieve generation status and metadata for a dossier |
| `GET` | `/dossiers/{user_id}/{dossier_id}/download` | Download the generated PDF (`application/pdf`) |
| `GET` | `/dossier/{user_id}/{scheme_code}` | Retrieve scheme-specific dossier payload |

## 9. Admin Authentication & Monitoring (`/api/v1/admin/*`)

### Authentication
| Method | Path | Description |
|---|---|---|
| `POST` | `/api/v1/auth/login` | Authenticate Admin user against configured `ADMIN_LOGIN_EMAIL` / `ADMIN_PASSWORD` |
| `GET` | `/api/v1/auth/me` | Verify current Admin session token |
| `POST` | `/api/v1/auth/logout` | Sign out |

### Operations, Businesses, Workflows & Agents
| Method | Path | Description |
|---|---|---|
| `GET` | `/api/v1/admin/dashboard/summary` | Global counts (businesses, workflows, executions, LLM tokens/cost, PostgreSQL health) |
| `GET` | `/api/v1/admin/businesses` | Searchable, paginated list of registered businesses |
| `GET` | `/api/v1/admin/businesses/{user_id}` | Full live business detail (profile, collection, documents, BI, workflows, agent executions) |
| `GET` | `/api/v1/admin/operations/summary` | Evidence, verification, and workflow summary |
| `GET` | `/api/v1/admin/agents` | Agent status overview (`/api/v1/admin/agents/status` alias) |
| `GET` | `/api/v1/admin/agents/executions` | List agent execution traces (`/api/v1/admin/agent-executions` alias) |
| `GET` | `/api/v1/admin/agents/{agent_id}` | Single agent summary |
| `GET` | `/api/v1/admin/agents/{agent_id}/executions` | Executions filtered by agent |
| `GET` | `/api/v1/admin/agent-executions/{execution_id}` | Single execution trace detail |
| `GET` | `/api/v1/admin/workflows` | List workflow executions (`/api/v1/orchestrator/admin/workflows` alias) |
| `GET` | `/api/v1/admin/workflows/{workflow_id}` | Workflow detail (`/api/v1/admin/workflow-executions/{workflow_id}` alias) |
| `GET` | `/api/v1/admin/conversations` | Paginated conversation sessions |
| `GET` | `/api/v1/admin/conversations/{conversation_id}/trace` | Full chronological conversation, workflow, agent, and LLM trace |
| `GET` | `/api/v1/admin/operations/graph/{user_id}` | Read-only BTEG graph nodes, edges, and `T1`/`T2`/`T3` breakdown (`/api/admin/operations/graph/{user_id}` alias) |
| `GET` | `/api/v1/admin/llm-usage` | Aggregated LLM token & cost metrics (`/api/v1/admin/llm/usage` alias) |
| `GET` | `/api/v1/admin/llm/calls` | Paginated individual LLM call logs |
| `GET` | `/api/v1/admin/llm/calls/{call_id}` | Single LLM call detail |
| `GET` | `/api/v1/admin/llm/providers` | Provider summary |
| `GET` | `/api/v1/admin/dossiers` | List generated loan dossiers across businesses |
| `GET` | `/api/v1/admin/dossiers/{dossier_id}` | Dossier detail & version metadata |
| `GET` | `/api/v1/admin/dossiers/{dossier_id}/download` | Authenticated Admin PDF download |
| `GET` | `/api/v1/admin/audit-logs` | Admin & workflow audit log stream |
| `GET` | `/api/v1/admin/system/health` | Backend, PostgreSQL, Alembic version, and provider configuration status (`/api/v1/admin/health` alias) |

*(Legacy session-scoped admin endpoints also exist in `backend/app/api/routes.py` under `/admin/sessions/{session_id}/*` and `/admin/global/cost-summary`.)*
