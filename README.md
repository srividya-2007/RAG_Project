# ResearchIQ — Multi-Agent Research & Intelligence Assistant

**ResearchIQ** is a full-stack enterprise AI SaaS platform for running multi-agent research workflows, executing hybrid Retrieval-Augmented Generation (RAG) over organizational documents, monitoring platform security in real time, and exporting citation-grounded reports with strict role-based access control (RBAC).

---

## Table of Contents

1. [How the Project Works (End-to-End Flows)](#1-how-the-project-works-end-to-end-flows)
2. [Architecture Diagram](#2-architecture-diagram)
3. [Backend Module & Function Reference](#3-backend-module--function-reference)
4. [Frontend Module & Component Reference](#4-frontend-module--component-reference)
5. [Technology Stack](#5-technology-stack)
6. [Environment Variables & Gmail SMTP Setup](#6-environment-variables--gmail-smtp-setup)
7. [Database Setup & Secure Admin Provisioning](#7-database-setup--secure-admin-provisioning)
8. [Running Locally & With Docker Compose](#8-running-locally--with-docker-compose)
9. [API Reference](#9-api-reference)
10. [Testing](#10-testing)

---

## 1. How the Project Works (End-to-End Flows)

### A. HTTP Security & Telemetry Pipeline
Every request entering [backend/main.py](backend/main.py) passes through four middleware layers before hitting a FastAPI router:
1. **`ApiUsageMiddleware`** ([`api_usage_middleware.py`](backend/app/security/api_usage_middleware.py)) — measures exact endpoint latency (`response_time_ms`), HTTP status code, `user_id`, `organization_id`, and LLM token usage, persisting rows to the `api_usage` table for Admin analytics.
2. **`RateLimitMiddleware`** ([`rate_limit.py`](backend/app/security/rate_limit.py)) — enforces per-IP sliding-window quotas (`RATE_LIMIT_PER_MINUTE` for `/api/*`, stricter `AUTH_RATE_LIMIT_PER_MINUTE` for `/api/auth/*`) via Redis (when connected) or a thread-safe in-memory fallback, logging HTTP `429` blocked attempts into `security_events`.
3. **`SecurityHeadersMiddleware`** ([`headers.py`](backend/app/security/headers.py)) — attaches `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`, `Permissions-Policy`, and `Content-Security-Policy` headers.
4. **`CORSMiddleware`** — restricts cross-origin browser access to `CORS_ORIGINS`.

### B. Authentication, Email Verification & Refresh Token Rotation
1. **Signup (`signup_user`)**:
   - Rejects public self-registration for `administrator` / `admin` / `superadmin` with HTTP `403` and triggers a high-severity `blocked_admin_self_registration` security alert.
   - Allows `research_analyst`, `researcher`, and `team_manager`.
   - Hashes passwords with **Argon2id** (`hash_password`), creates/links an `Organization`, generates a SHA-256 hashed 24-hour verification token, and dispatches a verification link via SMTP (`send_verification_email`) when configured.
2. **Login (`login_user`)**:
   - Checks account activation and temporary lockouts (`locked_until`).
   - On invalid password, increments `failed_login_attempts`, locks the account after `PASSWORD_LOCKOUT_THRESHOLD` failures, and runs `detect_suspicious_login_pattern` to flag potential brute-force bursts across 10 minutes.
   - On success, creates a `UserSession` row, issues a short-lived **JWT access token** containing `sid` (session ID), `roles`, and `permissions`, plus a **rotating JWT refresh token** and a double-submit **CSRF token**.
3. **Refresh Rotation & Replay Detection (`rotate_refresh_token`)**:
   - Validates refresh JWT signature, active session status, and stored `refresh_token_jti` + `refresh_token_hash`.
   - If a previously rotated refresh token is replayed, all active sessions for that user are immediately revoked and a `critical` `refresh_token_reuse_suspected` security event is recorded and broadcast to Administrators.

### C. Document Ingestion & Hybrid RAG Pipeline
1. **Validation & Extraction**: `validate_uploaded_file` verifies extension (`.pdf`, `.docx`, `.txt`, `.csv`), byte size (`MAX_UPLOAD_SIZE_MB`), and magic bytes/headers (`%PDF-`, `PK\x03\x04` OOXML ZIP, valid UTF-8/Latin-1 without null bytes). `extract_document_segments` extracts text while preserving `page_number` (PDF) or `section_title` (DOCX headings/tables, CSV row batches, TXT sections).
2. **Chunking & Embeddings**: `chunk_segments` splits text into overlapping semantic chunks (`RecursiveCharacterTextSplitter`), `EmbeddingService` encodes chunks via `SentenceTransformer` (`all-MiniLM-L6-v2`), and `ChromaVectorStore.upsert_chunks` stores vectors with `organization_id`, `uploaded_by`, `document_id`, `file_type`, and `access_scope` metadata.
3. **Hybrid Retrieval (`hybrid_retrieve`)**:
   - Queries accessible documents (`get_accessible_document_ids` enforces strict organization/team/owner isolation).
   - Executes **ChromaDB cosine similarity search** + **BM25 lexical scoring** (`BM25Okapi`) and fuses rankings using **Reciprocal Rank Fusion (RRF)** + blended relevance scoring (`0.65 * vector + 0.35 * lexical + RRF boost`).
   - `answer_from_rag_hits` generates inline-cited answers when an LLM key is configured, returns verbatim ChromaDB evidence passages in transparent Development Extractive Mode when no LLM key is set, or clearly states insufficient evidence if relevance falls below threshold.

### D. 7-Agent LangGraph Workflow & Live WebSocket Streaming
`build_research_graph` in [graph.py](backend/app/agents/graph.py) compiles a `StateGraph` orchestrated asynchronously by `execute_research_task_async` in [runner.py](backend/app/workflows/runner.py):
```
START
  → supervisor_agent_node        (analyzes intent, plans subtasks, sets execution_mode)
  → memory_retrieve_node       (loads user- & org-isolated MemoryRecord context if consented)
  → [Conditional Router: _route_after_memory]
       ├── document mode ──→ document_retrieval_node
       └── quick/deep/comparative/fact_verification ──→ [Parallel: web_research_node + document_retrieval_node]
  → analysis_node                (cross-source patterns, comparisons, contradictions)
  → fact_checking_node           (verifies claims against retrieved evidence; never invents citations)
  → report_generation_node       (creates structured summary, methodology, findings, limitations, conclusion)
  → memory_save_node             (persists isolated MemoryRecord summary)
END
```
- **Live Streaming & Guardrails**: `_run_with_guardrails` tracks start/finish durations, handles retries (`MAX_AGENT_RETRIES`), respects user cancellation (`CancellationRegistry`), updates `agent_executions` in PostgreSQL, and pushes live updates over WebSocket rooms (`task:{task_id}`, `user:{user_id}`, `org:{org_id}:analytics`, `security:alerts`).

---

## 2. Architecture Diagram

```
┌──────────────────────────────────────────────────────────────────────┐
│                   React 19 + TypeScript + Tailwind UI                │
│  Role Dashboards │ Research Workspace │ RAG Library │ Security UI    │
└───────────────┬──────────────────────────────────┬───────────────────┘
                │ REST (Axios + JWT Rotation)      │ WebSockets (Live)
┌───────────────▼──────────────────────────────────▼───────────────────┐
│                    FastAPI + Security Middleware                     │
│  SecurityHeaders • RateLimiter • ApiUsageTracker • CSRF • RBAC       │
├─────────────────────────────┬────────────────────────────────────────┤
│  LangGraph 7-Agent Engine   │  Hybrid RAG Pipeline                   │
│  • Supervisor Agent         │  • PDF / DOCX / TXT / CSV Extractors   │
│  • Memory Agent             │  • Recursive Semantic Chunker          │
│  • Web Research Agent       │  • Sentence-Transformers Embeddings    │
│  • Document Retrieval Agent │  • ChromaDB Cosine + BM25 + RRF        │
│  • Analysis Agent           │                                        │
│  • Fact-Checking Agent      │                                        │
│  • Report Generation Agent  │                                        │
└───────────────┬─────────────┴──────────────────┬─────────────────────┘
                │                                │
    ┌───────────▼──────────┐         ┌───────────▼──────────┐
    │   PostgreSQL (ORM +  │         │  ChromaDB Vector DB  │
    │   Alembic Migrations)│         │  + Optional Redis    │
    └──────────────────────┘         └──────────────────────┘
```

---

## 3. Backend Module & Function Reference

### Core, Database & Seeding
| File | Classes / Functions | Feature & Responsibility |
|---|---|---|
| `backend/main.py` | `lifespan`, `http_exception_handler`, `validation_exception_handler`, `root` | FastAPI initialization, middleware stack, safe `jsonable_encoder` 422 validation serialization, Swagger (`/docs`), ReDoc (`/redoc`). |
| `backend/app/core/config.py` | `Settings`, `get_settings`, `get_active_llm_key`, `is_llm_configured`, `is_web_search_configured`, `is_smtp_configured`, `missing_env_vars_summary` | Pydantic Settings loading `.env`; validates LLM, Search, and SMTP readiness without exposing secrets. |
| `backend/app/core/redis_client.py` | `RedisCoordinator` (`connect`, `health`, `check_rate_limit`, `set_cache`, `get_cache`) | Optional Redis sliding-window rate limiter & cache with automatic thread-safe in-memory fallback. |
| `backend/app/core/websocket_manager.py` | `WebSocketManager` (`connect`, `disconnect`, `broadcast`, `active_connections_count`) | Room-scoped WebSocket connection registry for notifications, live agent steps, security alerts, and analytics refreshes. |
| `backend/app/database/base.py` | `Base`, `UUIDPrimaryKeyMixin`, `TimestampMixin`, `JSONType`, `utcnow` | SQLAlchemy 2.0 base using UUID PKs, timezone-aware UTC timestamps, and `JSONB` (PostgreSQL) / `JSON` (SQLite tests). |
| `backend/app/database/session.py` | `_create_engine`, `get_db`, `check_database_health` | Database engine/session factory with connection pool health checks and SQLite FK pragma support. |
| `backend/app/database/seed.py` | `seed_roles_and_permissions`, `provision_administrator`, `main` | Idempotently seeds all 4 roles & 23 granular permissions; securely provisions Admins via CLI using `ADMIN_PROVISION_SECRET`. |

### Authentication & Security (`backend/app/auth/`, `backend/app/security/`)
| File | Classes / Functions | Feature & Responsibility |
|---|---|---|
| `app/auth/hashing.py` | `hash_password`, `verify_password`, `needs_rehash`, `hash_token`, `generate_secure_token` | Argon2id password hashing and SHA-256 token digests for session/reset/verification tokens. |
| `app/auth/jwt.py` | `TokenError`, `create_access_token`, `create_refresh_token`, `decode_access_token`, `decode_refresh_token` | HS256 JWT generation/verification separating access tokens (`sid`, `roles`, `permissions`) and refresh tokens (`jti`). |
| `app/auth/dependencies.py` | `get_current_user`, `get_current_user_ws`, `require_roles`, `require_permissions`, `_validate_user_and_session` | Enforces active session checks, account lockout/activation checks, and RBAC authorization; logs unauthorized access attempts to `security_events`. |
| `app/security/sanitization.py` | `sanitize_text`, `sanitize_filename`, `validate_uploaded_file` | XSS tag stripping via `nh3`, safe filenames, file size limits, and binary magic-byte inspection. |
| `app/security/csrf.py` | `generate_csrf_token`, `verify_csrf_protection` | Double-submit CSRF cookie/header + Origin/Referer verification for cookie-backed refresh flows. |
| `app/security/audit.py` | `record_audit_log`, `record_security_event`, `_notify_admins_of_security_event`, `detect_suspicious_login_pattern` | Immutable audit logs, suspicious activity detection (flags events as `requires_review`/`suspicious`), and live Admin WebSocket security alerts. |
| `app/security/headers.py` | `SecurityHeadersMiddleware` | Hardened HTTP response security headers + CSP. |
| `app/security/rate_limit.py` | `RateLimitMiddleware` | Sliding-window API & Auth rate limiting with real-time `security_events` logging of blocked `429` traffic. |
| `app/security/api_usage_middleware.py` | `ApiUsageMiddleware` | Records HTTP method, path, status, latency, and token metrics into PostgreSQL `api_usage`. |

### Hybrid RAG Pipeline (`backend/app/rag/`)
| File | Classes / Functions | Feature & Responsibility |
|---|---|---|
| `app/rag/extractors.py` | `ExtractedSegment`, `clean_text`, `extract_document_segments` | Extracts structured text from PDF (`pypdf`), DOCX (`python-docx` headings & tables), CSV (row batches), and TXT. |
| `app/rag/chunker.py` | `TextChunk`, `chunk_segments` | Splits extracted segments into overlapping chunks with page/section attribution and token estimates. |
| `app/rag/embeddings.py` | `EmbeddingService` (`embed_texts`, `embed_query`, `status`) | Lazy-loaded `SentenceTransformer` embeddings (with deterministic test projection when `RESEARCHIQ_TEST_EMBEDDINGS=1`). |
| `app/rag/vector_store.py` | `ChromaVectorStore` (`upsert_chunks`, `delete_document_chunks`, `query`, `stats`) | ChromaDB persistent/HTTP client enforcing organization and document metadata filters. |
| `app/rag/pipeline.py` | `get_accessible_document_ids`, `hybrid_retrieve`, `answer_from_rag_hits` | Multi-tenant access isolation, ChromaDB + BM25 + RRF hybrid retrieval, retrieval evaluation metrics, and citation-grounded answering. |

### LangGraph Multi-Agent System & Workflows (`backend/app/agents/`, `backend/app/workflows/`)
| File | Classes / Functions | Feature & Responsibility |
|---|---|---|
| `app/agents/state.py` | `SupervisorPlan`, `AnalysisOutput`, `ClaimVerificationItem`, `FactCheckOutput`, `ReportDraftOutput`, `ResearchState` | Pydantic structured output schemas and LangGraph `TypedDict` state with parallel merge reducers. |
| `app/agents/llm_factory.py` | `get_runtime_ai_settings`, `get_chat_model` | Provider adapter supporting OpenAI, Google Gemini, Anthropic, and OpenAI-compatible endpoints. |
| `app/agents/web_search.py` | `perform_web_search` | Live search API calls for Tavily, Serper, and Brave; returns explicit config state when keys are missing. |
| `app/agents/nodes.py` | `CancellationRegistry`, `_run_with_guardrails`, `supervisor_agent_node`, `memory_retrieve_node`, `web_research_node`, `document_retrieval_node`, `analysis_node`, `fact_checking_node`, `report_generation_node`, `memory_save_node` | All 7 specialized agents with retry handling, cancellation checks, DB step logging, and live WebSocket broadcasts. |
| `app/agents/graph.py` | `_route_after_memory`, `build_research_graph` | Compiles LangGraph `StateGraph` with conditional routing and parallel web/document retrieval fan-out. |
| `app/workflows/runner.py` | `execute_research_task_async`, `_dedupe_citations` | Orchestrates graph execution in worker threads, updates `ResearchTask` & `Message`, optionally generates `Report`, and triggers notifications. |

### Services, Analytics & API Routers (`backend/app/services/`, `backend/app/analytics/`, `backend/app/api/`)
| File | Classes / Functions | Feature & Responsibility |
|---|---|---|
| `app/services/auth_service.py` | `signup_user`, `login_user`, `rotate_refresh_token`, `logout_session`, `verify_email_token`, `request_password_reset`, `reset_password_with_token`, `send_verification_email`, `_send_email_if_configured` | Complete auth lifecycle, Argon2id verification, lockout protection, token rotation, and HTML+text Gmail/SMTP verification emails. |
| `app/services/document_service.py` | `ingest_uploaded_document`, `delete_document_by_id` | Handles upload validation, SHA-256 hashing, extraction, embedding, ChromaDB upsert, and clean deletion. |
| `app/services/report_service.py` | `create_report`, `list_accessible_reports`, `get_report_for_user`, `export_report_pdf`, `export_report_docx`, `share_report`, `review_report` | Access-controlled report CRUD, user/team sharing, manager approval workflow, and binary PDF (ReportLab) & DOCX exports. |
| `app/services/notification_service.py` | `create_notification`, `list_user_notifications` | Persists notifications in PostgreSQL and pushes live toast alerts over WebSockets. |
| `app/analytics/service.py` | `get_overview_analytics`, `get_research_analytics`, `get_agent_analytics`, `get_team_analytics`, `get_security_analytics`, `get_platform_analytics` | Pure PostgreSQL aggregation queries backing every chart across role dashboards. |
| `app/api/*.py` | `auth.py`, `users.py`, `documents.py`, `research.py`, `agents.py`, `reports.py`, `teams.py`, `analytics.py`, `security.py`, `notifications.py`, `admin.py`, `ws.py`, `router.py` | REST endpoints and WebSocket channels with Pydantic validation, RBAC enforcement, and Swagger documentation. |

---

## 4. Frontend Module & Component Reference

| Area | File(s) | Features Used & Purpose |
|---|---|---|
| **Routing & Auth State** | `src/App.tsx`, `src/routes/ProtectedRoute.tsx`, `src/context/AuthContext.tsx`, `src/services/api.ts` | Role-gated React Router v7 routes (`ProtectedRoute`), Axios JWT interceptor with queued single-flight refresh token rotation and CSRF header support. |
| **Live WebSockets & Toasts** | `src/context/WebSocketContext.tsx`, `src/context/ToastContext.tsx` | Persistent WebSocket subscriptions for notifications (`/ws/notifications`), analytics ticks (`/ws/analytics`), and live agent steps (`/ws/research/{task_id}`). |
| **Theme & Layout** | `src/layouts/DashboardLayout.tsx`, `src/components/ui/index.tsx` | White & Emerald (`#16A34A` / `#14532D` / `#F8FAFC`) SaaS shell with role-filtered sidebar, breadcrumbs, global RAG search, live notifications bell, profile menu, and reusable UI primitives (`Card`, `Button`, `Badge`, `StatCard`, `Modal`, `Skeleton`, `EmptyState`, `ErrorState`). |
| **Charts** | `src/components/charts/AnalyticsCharts.tsx` | Recharts `ActivityLineChart`, `ComparisonBarChart`, `DistributionPieChart`, and `ChartCard` with loading/empty states and interactive tooltips. |
| **Auth Pages** | `LandingPage.tsx`, `SignupPage.tsx`, `LoginPage.tsx`, `ForgotPasswordPage.tsx`, `ResetPasswordPage.tsx`, `VerifyEmailPage.tsx`, `UnauthorizedPage.tsx` | Registration with role dropdown (blocking Admin self-signup), email verification flow, password reset, and RBAC fallback page. |
| **Role Dashboards** | `ResearchAnalystDashboard.tsx`, `ResearcherDashboard.tsx`, `TeamManagerDashboard.tsx`, `AdminDashboard.tsx` | Role-tailored KPI cards, Recharts visualizations, date-range filters, research notes, pending report approvals, and infrastructure health cards. |
| **Core Workspaces** | `ResearchWorkspacePage.tsx`, `LiveAgentWorkflowPanel.tsx`, `ConfigurationBanner.tsx`, `DocumentsPage.tsx`, `ReportsPage.tsx`, `SecurityDashboardPage.tsx`, `TeamManagementPage.tsx`, `AdminManagementPage.tsx`, `ConfigurationPage.tsx`, `ProfileSecurityPage.tsx` | Multi-mode AI research chat + live 7-agent pipeline monitor, document upload & hybrid RAG Q&A, PDF/DOCX report center, live security alert stream & session termination, team task assignment, user/audit administration, and non-secret AI/SMTP provider setup screen. |

---

## 5. Technology Stack

- **Frontend:** React 19, TypeScript, Vite, Tailwind CSS, Lucide Icons, Recharts, Axios, React Router v7, Framer Motion
- **Backend:** Python 3.12+, FastAPI, Pydantic v2, SQLAlchemy 2, Alembic, WebSockets, ReportLab (PDF), `python-docx` (DOCX)
- **AI & Multi-Agent:** LangGraph, LangChain (`langchain-openai`, `langchain-google-genai`, `langchain-anthropic`), structured outputs, retries, cancellation
- **RAG & Storage:** ChromaDB, Sentence-Transformers (`all-MiniLM-L6-v2`), `rank-bm25`, PostgreSQL, optional Redis
- **Security:** Argon2id (`argon2-cffi`), JWT access & rotating refresh tokens (`PyJWT`), account lockout, rate limiting, `nh3` XSS sanitization, RBAC, security audit trails

---

## 6. Environment Variables & Gmail SMTP Setup

Copy `.env.example` to `.env`:
```bash
cp .env.example .env
```

Key environment variables (secrets stay **only** in `.env`, never in frontend code):

| Variable | Purpose | Notes |
|---|---|---|
| `DATABASE_URL` | PostgreSQL connection URL | `postgresql+psycopg://researchiq:researchiq_dev_password@localhost:5432/researchiq` (or `sqlite:///...` for isolated local dev) |
| `REDIS_URL` | Optional Redis connection | Leave blank to use automatic in-process fallback |
| `JWT_SECRET_KEY` / `JWT_REFRESH_SECRET_KEY` | Token signing secrets | Use strong 64+ char random hex strings in production |
| `ADMIN_PROVISION_SECRET` | CLI Administrator provisioning secret | Required by `app.database.seed provision-admin` |
| `LLM_PROVIDER` / `LLM_MODEL` | Active LLM backend & model | `openai`, `gemini`, `anthropic`, or `openai_compatible` |
| `OPENAI_API_KEY` / `GEMINI_API_KEY` / `ANTHROPIC_API_KEY` | External LLM API key | Optional in dev when `ALLOW_DEV_EXTRACTIVE_MODE=true` |
| `WEB_SEARCH_PROVIDER` & `TAVILY_API_KEY` / `SERPER_API_KEY` / `BRAVE_SEARCH_API_KEY` | External Web Search API | Optional in dev; never fabricates URLs when unset |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM_EMAIL` | Outbound verification & reset email | For Gmail: `smtp.gmail.com`, port `587`, your Gmail address, and a 16-char **Google App Password** |

> **Development Extractive Mode:** When LLM or Web Search API keys are omitted, ResearchIQ displays an explicit setup banner linking to `/configuration` and executes document processing, ChromaDB hybrid RAG retrieval, LangGraph state transitions, reports, analytics, and security monitoring without fabricating synthetic LLM text or fake URLs.

---

## 7. Database Setup & Secure Admin Provisioning

1. Inspect [database/schema.sql](database/schema.sql) for the full normalized PostgreSQL schema.
2. Run Alembic migrations from `backend/`:
   ```bash
   alembic upgrade head
   ```
3. Seed roles and permissions:
   ```bash
   python -m app.database.seed seed
   ```
4. **Provision an Administrator securely** (public `/api/auth/signup` blocks Administrator self-registration with HTTP `403`):
   ```bash
   python -m app.database.seed provision-admin --email admin@yourorg.org --name "Platform Admin" --org "Your Org"
   ```

---

## 8. Running Locally & With Docker Compose

### Option A: Local Development
**Backend (`http://localhost:8000`):**
```bash
cd backend
python -m venv .venv
# Windows PowerShell: .venv\Scripts\Activate.ps1
# Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
alembic upgrade head
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

**Frontend (`http://localhost:5173`):**
```bash
cd frontend
npm install
npm run dev
```

### Option B: Docker Compose (`http://localhost:3000`)
```bash
cp .env.example .env
docker compose up --build -d
docker compose exec backend python -m app.database.seed provision-admin --email admin@yourorg.org --name "Platform Admin"
```
- Frontend: `http://localhost:3000`
- Backend Swagger UI: `http://localhost:8000/docs`

---

## 9. API Reference

- **Auth (`/api/auth`):** `POST /signup`, `POST /login`, `POST /refresh`, `POST /logout`, `POST /forgot-password`, `POST /reset-password`, `POST /verify-email`, `POST /resend-verification`, `GET /me`
- **Users (`/api/users`):** `GET/PUT /me`, `POST /me/change-password`, `GET /me/sessions`, `DELETE /me/sessions/{id}`, `GET /me/login-history`
- **Documents & RAG (`/api/documents`):** `POST /upload`, `GET /`, `GET /{id}`, `DELETE /{id}`, `POST /search`
- **Research (`/api/research`):** `POST /query`, `GET /history`, `GET /{id}`, `DELETE /{id}`, `/conversations/list`, `/conversations/{id}/save`, `/memory/list`, `/notes/list`, `/notes`
- **Agents (`/api/agents`):** `POST /execute`, `GET /status/{id}`, `GET /executions`, `POST /cancel/{id}`
- **Reports (`/api/reports`):** `POST /`, `GET /`, `GET /{id}`, `PUT /{id}`, `DELETE /{id}`, `POST /{id}/share`, `POST /{id}/review`, `GET /{id}/export?format=pdf|docx`
- **Teams (`/api/teams`):** `GET /org-members`, `GET/POST /`, `POST/DELETE /{id}/members`, `POST /{id}/assign-task`
- **Analytics (`/api/analytics`):** `GET /overview`, `GET /research`, `GET /agents`, `GET /team`, `GET /security`, `GET /platform`
- **Security (`/api/security`):** `GET /dashboard`, `GET /events`, `PUT /events/{id}/review`, `GET /sessions`, `DELETE /sessions/{id}`
- **Admin (`/api/admin`):** `GET /users`, `PUT /users/{id}/status`, `PUT /users/{id}/role`, `POST /users/provision-admin`, `GET /audit-logs`, `GET /system-health`, `GET/PUT /config`, `POST /config/test-llm`, `POST /config/test-search`
- **WebSockets (`/ws`):** `/ws/notifications`, `/ws/research/{task_id}`, `/ws/security`, `/ws/analytics`

---

## 10. Testing

### Backend Unit & Integration Tests
```bash
cd backend
pytest -v
```
Covers authentication, Argon2id & refresh token reuse detection, lockout, weak-password `422` validation, Gmail SMTP formatting, RBAC enforcement, document validation & ChromaDB hybrid RAG isolation, LangGraph multi-agent execution, PDF/DOCX exports, team task assignment, report reviews, admin system health/audit logs, Alembic migrations, and WebSocket connectivity.

### Frontend TypeScript & Production Bundle Verification
```bash
cd frontend
npm run build
```
