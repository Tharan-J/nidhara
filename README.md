# NIDHARA

**An evidence-driven, voice-first financial companion that helps Indian MSMEs understand their business finances and prepare for formal credit.**

![Python](https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115.6-009688?logo=fastapi&logoColor=white)
![LangGraph](https://img.shields.io/badge/LangGraph-0.2.60-1B4332)
![Flutter](https://img.shields.io/badge/Flutter-Dart%20%5E3.14.0-02569B?logo=flutter&logoColor=white)
![Next.js](https://img.shields.io/badge/Next.js-16.5.1-000000?logo=next.js&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-4169E1?logo=postgresql&logoColor=white)

Nidhara combines a **Flutter mobile application** (with multilingual voice and document capture), a **FastAPI + LangGraph multi-agent backend** backed by **PostgreSQL** and a **NetworkX Business Transaction Evidence Graph (BTEG)**, and a **Next.js Admin & Operations Dashboard** with live agent, workflow, LLM cost, and dossier observability.

> **Important:** Nidhara is a financial-organization and credit-readiness companion. It does **not** issue loans, guarantee lender approval, or replace lender underwriting.

---

## Table of Contents

- [The Problem](#the-problem)
- [Existing Ecosystem and the Gap](#existing-ecosystem-and-the-gap)
- [The Nidhara Solution](#the-nidhara-solution)
- [Core Features](#core-features)
- [System & Agentic Architecture](#system--agentic-architecture)
- [Evidence Architecture (BTEG)](#evidence-architecture-bteg)
- [Workflow Architecture](#workflow-architecture)
- [Financial Intelligence](#financial-intelligence)
- [Dynamic Loan Dossier PDF Generation](#dynamic-loan-dossier-pdf-generation)
- [Technology Stack](#technology-stack)
- [Repository Structure](#repository-structure)
- [Prerequisites & Local Setup](#prerequisites--local-setup)
- [Environment Variables](#environment-variables)
- [API Documentation](#api-documentation)
- [Admin Dashboard](#admin-dashboard)
- [Testing](#testing)
- [Deployment](#deployment)
- [Limitations & Roadmap](#limitations--roadmap)
- [Contribution & Project Status](#contribution--project-status)
- [License](#license)

---

## The Problem

Micro, Small, and Medium Enterprises (MSMEs) in India frequently operate with fragmented financial records:

- **Informal & scattered records:** Sales, supplier bills, and cash/UPI receipts are split across handwritten notebooks, WhatsApp photos, paper invoices, and bank statements.
- **Digital & financial literacy barriers:** Traditional accounting tools assume English proficiency and double-entry bookkeeping knowledge.
- **Difficulty proving creditworthiness:** Owners may run healthy cash flows yet struggle to assemble structured financial proof for banks or NBFCs.
- **Complex scheme landscape:** Navigating government schemes (e.g., PMMY Mudra tiers, PMEGP, PM Vishwakarma, CGTMSE) and eligibility rules is opaque.
- **High underwriting cost for lenders:** Unstructured, uncorroborated documents increase manual verification overhead for lenders.

---

## Existing Ecosystem and the Gap

India has strong digital public infrastructure—such as **Udyam Registration** for MSME formalization, **Account Aggregator (AA)** for consent-based financial data sharing, **DigiLocker / GSTN** for digital documents, bookkeeping apps, and **MSME Samadhaan** for delayed-payment redressal.

However, these tools largely assume either already-digitized ledgers or form-heavy self-service. Nidhara focuses on the **pre-underwriting bridge**: helping an MSME owner capture raw voice notes, paper bills, and bank statements, structure them into a provenance-tracked evidence graph, answer everyday business questions, and—only when ready and requested—assemble a transparent, lender-readable readiness dossier.

---

## The Nidhara Solution

1. **Voice-First Business Onboarding:** Collects owner and business profile details in regional languages (via Sarvam STT/TTS) and persists permanent `user_id` / `business_id` identities.
2. **Document Collection & Extraction:** Accepts PDFs, JPG/JPEG, and PNG files (bank statements, sales/purchase invoices, receipts, handwritten ledgers), classifies them, and extracts structured transactions without running the full agent pipeline on every single upload.
3. **Evidence Classification & BTEG:** Normalizes records and builds a Business Transaction Evidence Graph with strict `T1` / `T2` / `T3` provenance tiers.
4. **Business Intelligence:** Answers revenue, expense, estimated vs. verified profit, cash-flow, and receivables questions using deterministic backend calculations.
5. **Readiness & Clarification Loop:** Identifies missing or inconsistent evidence and routes targeted clarification questions back through the Intake Agent.
6. **Receivables Analysis:** Tracks outstanding and overdue customer payments and supports reminder / MSME Samadhaan preparation.
7. **Loan Suitability & Prudence Assessment:** Evaluates loan purpose, financial prudence (e.g., recommending collecting overdue receivables first), and scheme eligibility only when the user expresses loan intent.
8. **Explicit PDF Dossier Generation:** Generates a dynamic, versioned, lender-friendly PDF dossier only on explicit user request.

---

## Core Features

### Implemented in the Repository
- **Dual Operating Modes (Mobile & Admin):** Completely isolated **Live Mode** (real FastAPI + PostgreSQL persistence) and **Mock / Demo Mode** (predefined fixtures for demonstrations), with no silent mock fallback in Live Mode.
- **Persistent Profiles & Collection Checklist:** `POST/GET/PATCH /business` and `GET/PATCH /checklist/{user_id}` with deferred processing via `POST /collection/{user_id}/complete`.
- **Multiformat Document Ingestion:** Upload, LLM/Vision classification, and structured extraction for `PDF`, `JPG/JPEG`, and `PNG` (`backend/app/services/ingestion.py`).
- **Voice & Text Intake:** Multilingual conversation turns (`/conversations/*`, `/ingest/voice`, `/ingest/photo`, `/ingest/text`) with Sarvam STT/TTS integration (`backend/app/core/sarvam.py`).
- **Unified LangGraph Orchestration:** PostgreSQL-backed `PostgresSaver` checkpointing, workflow execution records, and pause/resume clarification cycles.
- **Deterministic Business Intelligence:** Revenue, expenses, estimated vs. verified profit, cash movement, receivables ageing, customer/supplier breakdown, FY/custom date ranges, and chart payloads (`backend/app/services/business_intelligence.py`).
- **Loan Suitability & Dossier PDF:** Purpose classification, prudence check, scheme catalogue evaluation (`backend/nidhara_scheme_seed_catalogue.csv`), and adaptive ReportLab + Matplotlib PDF generation (`backend/app/services/dossier_pdf.py`).
- **Admin Observability Dashboard:** Protected by server-side token authentication (`/api/v1/auth/login`), showing live customer operations, workflows, agent executions, conversation traces, read-only BTEG visualization (ReactFlow), LLM token/cost logs, and dossier management.

### Planned / Partial Areas
- **Direct Account Aggregator / GSTN API live pull:** Currently `T1` bank-statement provenance is established from uploaded bank statement PDFs/records; live AA/GSTN OAuth pulls are not integrated.
- **Sarvam STT/TTS Usage Metering:** LLM token/cost accounting is persisted in `llm_call_log`, whereas Sarvam STT/TTS calls are not yet instrumented with separate cost rows (explicitly surfaced as uninstrumented in Admin LLM Usage).
- **Object Storage for PDFs & Media:** Uploaded files and generated PDFs are stored on local/container disk (`MEDIA_DIR`), not S3/GCS.

---

## System & Agentic Architecture

### High-Level System Architecture

```mermaid
flowchart LR
    User["MSME Owner"] -->|"Voice, Text, PDF/Photo"| Mobile["Flutter Mobile App\n(Riverpod + GoRouter + Dio)"]
    Mobile -->|"HTTPS / REST"| API["FastAPI Backend"]
    Admin["Admin / Operator"] -->|"Browser"| NextAdmin["Next.js Admin Dashboard\n(ReactFlow + Recharts)"]
    NextAdmin -->|"Bearer Auth + REST"| API

    API --> Intake["Intake Agent\n(Sole User Gateway)"]
    Intake -->|"Routes Intent"| Orch["LangGraph Orchestrator\n(Infrastructure + PostgresSaver)"]

    Orch --> Evidence["Evidence Agent\n(Sole BTEG Writer)"]
    Orch --> Readiness["Readiness Coach\n(Read-Only)"]
    Orch --> Receivables["Receivables Monitor\n(Read-Only)"]
    Orch --> BI["Deterministic BI Engine\n(Read-Only)"]
    Orch --> LSP["LSP Agent\n(Loan Workflow Only)"]

    Evidence <-->|"NetworkX JSON"| PG[("PostgreSQL 16\nProfiles, Checkpoints,\nTraces, Dossiers")]
    API <-->|"LLM / Vision"| LiteLLM["LiteLLM / Gemini"]
    API <-->|"STT / TTS / Vision"| Sarvam["Sarvam AI"]
```

### Specialist Agents & Orchestrator

The **Orchestrator** (`backend/app/agents/orchestrator.py` and `backend/app/agents/graph.py`) is workflow infrastructure—not a sixth specialist agent. **Intake Agent** is the sole user-facing gateway, and **Evidence Agent** is the sole writer to the BTEG.

| Agent | Implementation | Responsibility | Inputs | Outputs | Boundaries |
|---|---|---|---|---|---|
| **Intake Agent** | `backend/app/agents/intake.py` | User-facing communication, NLU intent classification, voice/media intake, clarification delivery & response capture | User text, voice audio, media, conversation history | Assistant reply, TTS audio, classified intent, structured claims | Cannot write BTEG directly; cannot execute specialists directly |
| **Evidence Agent** | `backend/app/agents/evidence.py` | Validates extractions, normalizes transactions, creates/links BTEG nodes & edges, detects duplicates/conflicts | Extracted document payloads, validated clarification claims | Updated BTEG snapshot, provenance counts | **Sole authorized BTEG writer** |
| **Readiness Coach** | `backend/app/agents/readiness_coach.py` | Evaluates completeness/consistency of business evidence and generates targeted clarification questions | BTEG view, collection/business context | Readiness score, `pending_clarifications` | **Read-only** on BTEG; routes questions via Orchestrator → Intake |
| **Receivables Monitor** | `backend/app/agents/receivables_monitor.py` | Identifies unpaid/overdue receivables, ageing, and recovery actions (including Samadhaan prep) | BTEG view, transaction records | Receivables summary, overdue flags, recovery actions | Cannot independently modify BTEG |
| **LSP Agent** | `backend/app/agents/lsp.py` | Loan purpose classification, prudence assessment, scheme eligibility matching, dossier assembly | Loan query, BTEG view, BI summary, scheme catalogue | Prudence decision, scheme checklist, LSP narrative | Runs **only** on explicit loan/dossier workflows |

---

## Evidence Architecture (BTEG)

The **Business Transaction Evidence Graph (BTEG)** (`backend/app/services/graph_store.py`) models relationships between source documents, transactions, counterparties (customers/suppliers), and corroboration links using **NetworkX**, persisted in PostgreSQL (`evidence_graph`).

### Evidence Provenance Tiers

Nidhara enforces exactly three evidence tiers across ingestion, BTEG, BI, Flutter, Admin, and PDF dossiers (no `T2` tier exists):

- **`T1` — Source-attested:** Information backed by authoritative source records (e.g., bank statement entries).
- **`T2` — Owner-provided documentary:** Information backed by owner-supplied documents (sales/purchase invoices, receipts, handwritten ledgers).
- **`T3` — Self-declared:** Information stated by the owner in conversation without documentary support.

### Integrity Guarantees
- **Corroboration & Deduplication:** Matched `T1` and `T2` records are linked rather than double-counted in BI totals.
- **Conflict Detection:** Conflicting amounts or dates across records are flagged in `conflicting_records` rather than silently overwritten.
- **No Tier Inflation:** BI, LSP, and dossier generation never upgrade `T3` or `T2` evidence to a stronger tier.

---

## Workflow Architecture

### 1. Collection & Business Processing (`POST /collection/{user_id}/complete`)
```mermaid
flowchart LR
    Upload["Document Uploads\n(PDF / JPG / PNG)"] --> Extract["Classify & Extract\n(Deferred Processing)"]
    Extract --> Complete["Explicit Completion\nPOST /collection/{user_id}/complete"]
    Complete --> Evidence["Evidence Agent\n(Write BTEG)"]
    Evidence --> Readiness["Readiness Coach\n(Check Gaps)"]
    Readiness -->|"Missing / Ambiguous"| Clarify["Pause Workflow\nIntake Clarification"]
    Clarify -->|"User Answer"| Evidence
    Readiness -->|"Ready"| Receivables["Receivables Monitor"]
    Receivables --> Done["Workflow Completed"]
```

### 2. Business Intelligence (`GET /bi/{user_id}/*` or Conversational BI)
- Triggered by financial questions (`business_intelligence` intent) or BI API calls.
- Queries persisted BTEG and transaction records via deterministic Python aggregation (`compute_business_intelligence()`).
- **Never** invokes Evidence Agent, Readiness Coach, or LSP.

### 3. Loan Assessment & Explicit Dossier Generation (`POST /lsp/query`, `POST /dossier/{user_id}/generate`)
```mermaid
flowchart LR
    Intent["User Loan Intent"] --> LSP["LSP Agent\nPurpose & Prudence"]
    LSP -->|"High Overdue Receivables"| Collect["Recommend Collecting\nReceivables First"]
    LSP -->|"Critical Gaps"| NotReady["Not Ready\nList Missing Items"]
    LSP -->|"Prudent"| Match["Scheme Eligibility\nMatching"]
    Match -->|"Explicit Dossier Request"| Dossier["Compose & Render\nReportLab PDF"]
    Dossier --> Validate["pypdf Validation\n& Versioned Save"]
    Validate --> Download["GET /dossiers/{user_id}/{id}/download"]
```

---

## Financial Intelligence

Implemented in `backend/app/services/business_intelligence.py`:

- **Deterministic Aggregation:** Sums, averages, period comparisons, growth/decline, customer & supplier concentrations, and receivables ageing are computed in Python—never delegated to LLM arithmetic.
- **Profit Distinction:** Explicitly separates `recorded_expenses_inr`, `estimated_profit_inr`, and `verified_profit_inr` (`profit_status`), returning `null` / warnings when data is missing instead of displaying `₹0`.
- **Time-Period Handling:** Supports today, yesterday, this/last week, this/last month, Indian financial year (`this_fy`, `last_fy`), and custom date ranges in IST, plus tier filtering (`T1`, `T2`, `T3`).
- **Unified Chart Payloads:** `GET /bi/{user_id}/charts` returns chart series derived from the exact same calculation output as conversational BI answers.

---

## Dynamic Loan Dossier PDF Generation

Implemented in `backend/app/services/dossier.py` and `backend/app/services/dossier_pdf.py`:

- **Explicit-Request Only:** Generated only when `POST /dossier/{user_id}/generate` is called or the user explicitly requests a dossier in the loan workflow.
- **Adaptive Section Composition:** Dynamically renders Section A (Business Overview), Section B (Financial Profile & Provenance), Section C (Matplotlib Financial Charts—generated only when non-empty data exists), Section D (Loan Request & Purpose), Section E (Scheme Eligibility), Section F (AI-Generated LSP Assessment & Insights), and Data Limitations. Empty fields/sections are omitted.
- **Lifecycle, Deduplication & Versioning:** Persists `Dossier` metadata (`generation_status`, `version`, `input_hash`, `pdf_file_size`, `data_snapshot_at`, `error_message`), prevents duplicate generation for identical inputs, preserves historical versions (`v1`, `v2`, ...), validates output with `pypdf.PdfReader`, and never exposes internal filesystem paths in API responses.
- **Disclaimer:** Clearly marks the LSP narrative as an AI-assisted readiness assessment, not a lender credit decision.

---

## Technology Stack

Verified from `backend/requirements.txt`, `mobileApp/pubspec.yaml`, `Admin/package.json`, and `backend/docker-compose.yml`:

| Layer | Technology |
|---|---|
| **Mobile** | Flutter, Dart (`^3.14.0`), Riverpod (`flutter_riverpod ^3.5.0`), GoRouter (`^18.1.5`), Dio (`^5.11.1`), `fl_chart`, `record`, `just_audio`, `file_picker`, `image_picker` |
| **Backend** | Python 3.11, FastAPI (`0.115.6`), Uvicorn (`0.34.0`), Pydantic (`2.10.4`) |
| **Orchestration** | LangGraph (`0.2.60`), `langgraph-checkpoint-postgres` (`2.0.9`) |
| **Database** | PostgreSQL 16, SQLAlchemy (`2.0.36`), Alembic (`1.14.0`), `psycopg` (`3.2.3`) |
| **Evidence Graph** | NetworkX (`3.4.2`) |
| **LLM Integration** | LiteLLM (`1.57.4`) with configured Gemini models |
| **Voice & Vision** | Sarvam AI REST integration (`saaras:v4` STT, `bulbul:v4-flash` TTS, `sarvam-vision-v1`) |
| **PDF & Charts** | ReportLab (`4.2.5`), Matplotlib (`3.10.0`), `pypdf` (`5.1.0`) |
| **Admin Dashboard** | Next.js (`16.5.1`), React (`18.3.1`), TypeScript (`^5`), Tailwind CSS (`^3.4.15`), Recharts (`^3.11.3`), ReactFlow (`^11.11.4`), Playwright (`^1.65.2`) |
| **Infrastructure** | Docker & Docker Compose |

---

## Repository Structure

```text
nidhara/
├── backend/
│   ├── alembic/                    # Alembic config & migrations (0001..0006)
│   ├── app/
│   │   ├── agents/                 # graph.py, orchestrator.py, intake.py, evidence.py, readiness_coach.py, receivables_monitor.py, lsp.py
│   │   ├── api/                    # routes.py (user APIs), admin_routes.py (auth & admin APIs)
│   │   ├── core/                   # config.py, auth.py, llm.py, observability.py, sarvam.py
│   │   ├── db/                     # models.py, session.py, seed.py, seed_lakshmi_demo.py
│   │   ├── schemas/                # state.py (Pydantic contracts & LangGraph state)
│   │   └── services/               # business_intelligence.py, collection.py, conversation.py, dossier.py, dossier_pdf.py, graph_store.py, ingestion.py, charts.py
│   ├── tests/                      # Pytest suite (pipeline, monitoring, conversation, phases 1-5, dossier PDF)
│   ├── docker-compose.yml          # PostgreSQL 16 + FastAPI API services
│   ├── Dockerfile
│   ├── nidhara_scheme_seed_catalogue.csv
│   └── requirements.txt
├── mobileApp/
│   ├── lib/
│   │   ├── app/                    # Router, theme, app shell
│   │   ├── core/                   # app_config.dart, app_mode.dart, api_client.dart, nidhara_backend_service.dart, storage, audio
│   │   ├── features/               # onboarding, home, business_profile, business_ledger, voice_assistant, documents, credit_journey, schemes
│   │   └── shared/                 # live_models.dart, core_providers.dart, live_workflow_providers.dart, widgets
│   ├── test/                       # Flutter unit & widget tests
│   └── pubspec.yaml
├── Admin/
│   ├── public/
│   │   ├── assets/                 # Landing & product visuals
│   │   └── downloads/              # Release APK (nidhara-app.apk) served by landing page
│   ├── src/
│   │   ├── app/                    # Landing page, /login, /admin/*, /business/*, /operations/*
│   │   ├── components/             # AdminShell, landing components, UI primitives
│   │   └── lib/                    # apiClient.ts, monitoringApi.ts, demoMode.ts, AuthProvider.tsx
│   ├── tests/                      # Playwright E2E specs
│   └── package.json
└── docs/
    └── API.md                      # Detailed FastAPI endpoint reference
```

---

## Prerequisites & Local Setup

### Prerequisites
- **Docker** & **Docker Compose** (for PostgreSQL 16 and FastAPI backend)
- **Flutter SDK** (Dart `^3.14.0`) + Android SDK / Chrome for mobile/web testing
- **Node.js** (`>= 20`) & **npm** (for the Next.js Admin dashboard)

### 1. Backend & PostgreSQL (Docker Compose)

Create `backend/.env` with your environment variables (see [Environment Variables](#environment-variables)), then start the database and API:

```bash
cd backend
docker compose up -d --build
```

Verify Alembic migrations are at `0007 (head)` and the API is healthy:

```bash
docker exec backend-api-1 alembic current
curl -sS http://127.0.0.1:8000/health
```

### 2. Admin Dashboard (`Admin/`)

```bash
cd Admin
npm install
npm run dev
```

The Admin dashboard runs on **`http://localhost:3001`** (`next dev -p 3001`). By default it connects to `NEXT_PUBLIC_API_BASE_URL` or falls back to `https://nidhara.onrender.com`; for local backend development, set:

```bash
NEXT_PUBLIC_API_BASE_URL=http://127.0.0.1:8000 npm run dev
```

### 3. Flutter Mobile App (`mobileApp/`)

```bash
cd mobileApp
flutter pub get
```

- **Default (Release APK / Deployed Backend):** Connects to `https://nidhara.onrender.com` in Live Mode (`mobileApp/build/app/outputs/flutter-apk/app-release.apk`, also downloadable from the Admin landing page at `/downloads/nidhara-app.apk`).
- **Local Backend on Physical Android Device (via USB):**
  ```bash
  adb reverse tcp:8000 tcp:8000
  flutter run --dart-define=NIDHARA_DEMO_MODE=false --dart-define=NIDHARA_API_BASE_URL=http://127.0.0.1:8000
  ```
- **Local Backend on Android Emulator:**
  ```bash
  flutter run --dart-define=NIDHARA_DEMO_MODE=false --dart-define=NIDHARA_API_BASE_URL=http://10.0.2.2:8000
  ```

---

## Environment Variables

Derived from `backend/app/core/config.py`, `backend/docker-compose.yml`, and `Admin/src/lib/apiClient.ts`:

| Variable | Purpose | Required |
|---|---|---|
| `DATABASE_URL` | PostgreSQL connection string (`postgresql://...`) | Yes (Docker Compose sets default for `db` service) |
| `GEMINI_API_KEY` | Primary Gemini API key used by LiteLLM | Yes (for live LLM/extraction) |
| `GEMINI_API_KEY_GENERAL` | Optional key override for general/intake calls | No |
| `GEMINI_API_KEY_VERIFICATION` | Optional key override for verification/readiness calls | No |
| `GEMINI_MODEL` | Model identifier (default `gemini-3.5-flash-lite`) | No |
| `SARVAM_API_KEY` | Sarvam AI key for STT (`saaras:v4`), TTS (`bulbul:v4-flash`), and Vision | Yes (for live voice/vision) |
| `ADMIN_LOGIN_EMAIL` | Admin sign-in email for `/api/v1/auth/login` | Yes (for Live Admin auth) |
| `ADMIN_PASSWORD` | Admin sign-in password for `/api/v1/auth/login` | Yes (for Live Admin auth) |
| `ADMIN_AUTH_SECRET` | HMAC secret for signing Admin session tokens | Recommended in production |
| `ADMIN_TOKEN_TTL_SECONDS` | Admin token lifetime in seconds (default `43200`) | No |
| `MEDIA_DIR` | Directory for uploaded files and generated PDFs (default `/app/media`) | No |
| `NEXT_PUBLIC_API_BASE_URL` | Admin frontend backend URL (defaults to `https://nidhara.onrender.com`) | No |

---

## API Documentation

See **[docs/API.md](docs/API.md)** for the full endpoint inventory across Business Profile, Checklist & Documents, Conversation & Voice, Clarifications, Business Intelligence, Receivables, LSP & Dossier PDF, and Admin Observability.

Interactive Swagger/OpenAPI docs are available at `/docs` on the running FastAPI server.

---

## Admin Dashboard

The Next.js Admin application (`Admin/`) provides:

- **Demo vs. Live Mode Toggle:** Isolated client state (`Admin/src/lib/demoMode.ts`). Live Mode requires signing in via `/login` (`POST /api/v1/auth/login`) and never silently falls back to demo fixtures.
- **Agent Operations (`/operations`):** Includes a **Live Customer / Business** dropdown selector to inspect a specific customer's profile, collection status, financial summary, live workflows, agent traces, and Intake Agent conversation turns.
- **Workflow & Agent Monitoring (`/operations/workflows`, `/operations/agents`, `/operations/explorer`):** Inspect LangGraph workflow states, completed nodes, durations, and failures.
- **Conversation Traces (`/operations/conversations`):** Chronological turn-by-turn view correlated with intents, workflows, and LLM calls.
- **Read-Only BTEG Explorer (`/operations/graph`):** Interactive ReactFlow visualization of evidence nodes, edges, and `T1`/`T2`/`T3` distribution.
- **LLM Observability (`/operations/llm-usage`):** Token counts, latency, error categories, and cost breakdown by provider, model, and agent.
- **Loan Dossiers (`/operations/dossiers`):** List, inspect version history, and download generated PDFs.

---

## Testing

### Backend (`pytest` inside `backend-api-1`)
```bash
docker exec backend-api-1 python -m pytest -v \
  tests/test_pipeline.py \
  tests/test_monitoring.py \
  tests/test_conversation.py \
  tests/test_phase1_collection.py \
  tests/test_phase2_orchestration.py \
  tests/test_phase3_bi.py \
  tests/test_phase5_admin.py \
  tests/test_dossier_pdf.py
```
Last verified full run: **29 passed, 0 failed**.

### Flutter (`mobileApp/`)
```bash
cd mobileApp
flutter test
```
Last verified run: **7 passed, 0 failed** (`test/phase4_live_integration_test.dart`).

### Admin (`Admin/`)
```bash
cd Admin
npx tsc --noEmit
npm run lint
npm run build
```
Last verified run: `tsc` and `next build` exited `0` (`0` errors); `eslint` exited `0` with `30` pre-existing unused-import warnings. Playwright E2E specs are located in `Admin/tests/`.

---

## Deployment

- **Current Prototype Deployment:**
  - Backend is containerized (`backend/Dockerfile`) and deployed on Render (`https://nidhara.onrender.com`) with a hosted PostgreSQL database and `alembic upgrade head` executed at startup.
  - Local development uses `backend/docker-compose.yml` (`db` + `api`).
- **Production Hardening Considerations:**
  - Replace local/container `MEDIA_DIR` storage with durable object storage (S3/GCS) so uploaded documents and generated PDFs survive container restarts/redeploys.
  - Enforce HTTPS everywhere, manage secrets via a dedicated secret manager, and restrict `CORSMiddleware` `allow_origins` to exact production domains.
  - Configure automated PostgreSQL backups, provider rate-limit/retry alerting, and Sarvam STT/TTS usage instrumentation.

---

## Limitations & Roadmap

- **Ephemeral Filesystem Storage:** On container platforms without persistent volumes attached to `/app/media`, generated PDFs and uploaded files do not persist across container restarts.
- **Sarvam Cost Instrumentation:** `llm_call_log` captures LiteLLM/Gemini calls; Sarvam STT/TTS usage is not yet logged to a cost table.
- **Live AA / GSTN Connectors:** Not yet integrated; `T1` evidence currently comes from uploaded bank statements.
- **Admin CORS Origins:** `backend/app/main.py` currently whitelists `localhost:3000/3001` and `127.0.0.1:3000/3001`; deploying Admin to a public domain requires adding that origin to `allow_origins`.

---

## Contribution & Project Status

- **Status:** Working prototype across Backend, Flutter Mobile App, and Next.js Admin Dashboard.
- **Engineering Principles:**
  - Intake Agent is the sole user-facing gateway.
  - Evidence Agent is the sole writer to the BTEG.
  - Financial calculations are deterministic Python, never LLM arithmetic.
  - `T1` / `T2` / `T3` provenance is strictly preserved without tier inflation.

---

## License

No `LICENSE` file is currently present in this repository. Licensing terms have not yet been specified.
