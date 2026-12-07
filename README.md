# ResearchIQ — Multi-Agent Research & Intelligence Assistant

ResearchIQ is a production-ready, enterprise AI SaaS platform for orchestrating multi-agent research workflows, executing hybrid Retrieval-Augmented Generation (RAG) over organizational documents, monitoring platform security in real time, and generating citation-grounded research reports.

---

## 1. Architecture Overview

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

### Multi-Agent Execution Flow
```
User Query
  → Supervisor Agent (intent, subtasks, mode routing)
  → Memory Agent (user-isolated history)
  → [Conditional/Parallel Branch]
       ├── Web Research Agent (Tavily / Serper / Brave when configured)
       └── Document Retrieval Agent (ChromaDB + BM25 Hybrid RAG)
  → Analysis Agent (cross-source comparisons, contradictions)
  → Fact-Checking Agent (claim verification, zero fabricated citations)
  → Report Generation Agent (structured brief, methodology, limitations)
  → Memory Persist Agent
```

---

## 2. Technology Stack

- **Frontend:** React 19, TypeScript, Vite, Tailwind CSS, Lucide Icons, Recharts, Axios, React Router v7, Framer Motion
- **Backend:** Python 3.12+, FastAPI, Pydantic v2, SQLAlchemy 2, Alembic, WebSockets, ReportLab (PDF), python-docx (DOCX)
- **AI & Agents:** LangGraph, LangChain (`langchain-openai`, `langchain-google-genai`, `langchain-anthropic`), structured outputs, cancellation & retries
- **RAG & Storage:** ChromaDB, Sentence-Transformers (`all-MiniLM-L6-v2`), `rank-bm25`, PostgreSQL, optional Redis
- **Security:** Argon2id password hashing, JWT access + rotating refresh tokens with replay-reuse detection, account lockout, sliding-window rate limiting, RBAC, XSS sanitization (`nh3`), magic-byte upload validation, security headers, audit logging

---

## 3. Environment Variables

Copy `.env.example` to `.env` before starting:

```bash
cp .env.example .env
```

Key environment variables (secrets stay **only** in backend `.env`, never in frontend code):

| Variable | Purpose | Default / Example |
|---|---|---|
| `DATABASE_URL` | PostgreSQL SQLAlchemy URL | `postgresql+psycopg://researchiq:researchiq_dev_password@localhost:5432/researchiq` |
| `REDIS_URL` | Optional Redis connection (falls back cleanly if unset) | `redis://localhost:6379/0` |
| `JWT_SECRET_KEY` | Access token signing secret (64+ chars in prod) | Change in `.env` |
| `JWT_REFRESH_SECRET_KEY` | Refresh token signing secret | Change in `.env` |
| `ADMIN_PROVISION_SECRET` | Secret required by CLI admin provisioning | Change in `.env` |
| `LLM_PROVIDER` | `openai`, `gemini`, `anthropic`, or `openai_compatible` | `openai` |
| `LLM_MODEL` | Active model identifier | `gpt-4o-mini` |
| `OPENAI_API_KEY` / `GEMINI_API_KEY` / `ANTHROPIC_API_KEY` | Provider API key matching `LLM_PROVIDER` | Optional in dev |
| `WEB_SEARCH_PROVIDER` | `tavily`, `serper`, or `brave` | `tavily` |
| `TAVILY_API_KEY` / `SERPER_API_KEY` / `BRAVE_SEARCH_API_KEY` | External web search key | Optional in dev |
| `ALLOW_DEV_EXTRACTIVE_MODE` | Permits transparent extractive RAG + workflow execution without fabricating LLM text when keys are absent | `true` |
| `CHROMA_PERSIST_DIR` | Local ChromaDB storage directory | `./data/chroma` |

> **Development Extractive Mode:** When an external LLM or Web Search API key is not provided, ResearchIQ explicitly indicates which environment variable is missing in the UI and Configuration page, and runs document ingestion, ChromaDB hybrid RAG retrieval, LangGraph orchestration, reports, analytics, and security monitoring without ever fabricating synthetic LLM or web results.

---

## 4. Database Setup & Secure Admin Provisioning

1. Ensure PostgreSQL is running and `DATABASE_URL` in `.env` points to your database.
2. Inspect [database/schema.sql](database/schema.sql) for the normalized 21+ table PostgreSQL DDL.
3. Run Alembic migrations from `backend/`:
   ```bash
   alembic upgrade head
   ```
4. Seed RBAC roles and permissions:
   ```bash
   python -m app.database.seed seed
   ```
5. **Provision an Administrator account securely** (public `/api/auth/signup` blocks Administrator self-registration with HTTP `403`):
   ```bash
   python -m app.database.seed provision-admin --email admin@yourorg.org --name "Platform Admin" --org "Your Org"
   ```

---

## 5. Running Locally (Without Docker)

### Backend
```bash
cd backend
python -m venv .venv
# Windows PowerShell: .venv\Scripts\Activate.ps1
# Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
alembic upgrade head
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```
API Swagger UI is available at `http://localhost:8000/docs` and ReDoc at `http://localhost:8000/redoc`.

### Frontend
```bash
cd frontend
npm install
npm run dev
```
Open `http://localhost:5173`.

---

## 6. Running with Docker Compose

```bash
cp .env.example .env
# Edit .env with strong JWT secrets and optional LLM/Search API keys
docker compose up --build -d
```
- **Frontend:** `http://localhost:3000`
- **Backend API & Swagger:** `http://localhost:8000/docs`
- **Provision initial Admin inside container:**
  ```bash
  docker compose exec backend python -m app.database.seed provision-admin --email admin@yourorg.org --name "Platform Admin"
  ```

---

## 7. API Endpoints Summary

- **Auth (`/api/auth`):** `POST /signup`, `POST /login`, `POST /refresh`, `POST /logout`, `POST /forgot-password`, `POST /reset-password`, `POST /verify-email`, `GET /me`
- **Users (`/api/users`):** `GET/PUT /me`, `POST /me/change-password`, `GET /me/sessions`, `DELETE /me/sessions/{id}`, `GET /me/login-history`
- **Documents & RAG (`/api/documents`):** `POST /upload`, `GET /`, `GET /{id}`, `DELETE /{id}`, `POST /search`
- **Research (`/api/research`):** `POST /query`, `GET /history`, `GET /{id}`, `DELETE /{id}`, `/conversations/list`, `/memory/list`, `/notes`
- **Agents (`/api/agents`):** `POST /execute`, `GET /status/{id}`, `GET /executions`, `POST /cancel/{id}`
- **Reports (`/api/reports`):** `POST /`, `GET /`, `GET /{id}`, `PUT /{id}`, `DELETE /{id}`, `POST /{id}/share`, `POST /{id}/review`, `GET /{id}/export?format=pdf|docx`
- **Teams (`/api/teams`):** `GET /org-members`, `GET/POST /`, `POST/DELETE /{id}/members`, `POST /{id}/assign-task`
- **Analytics (`/api/analytics`):** `GET /overview`, `GET /research`, `GET /agents`, `GET /team`, `GET /security`, `GET /platform`
- **Security (`/api/security`):** `GET /dashboard`, `GET /events`, `PUT /events/{id}/review`, `GET /sessions`, `DELETE /sessions/{id}`
- **Admin (`/api/admin`):** `GET /users`, `PUT /users/{id}/status`, `PUT /users/{id}/role`, `POST /users/provision-admin`, `GET /audit-logs`, `GET /system-health`, `GET/PUT /config`, `POST /config/test-llm`, `POST /config/test-search`
- **WebSockets (`/ws`):** `/ws/notifications`, `/ws/research/{task_id}`, `/ws/security`, `/ws/analytics`

---

## 8. Running Tests

### Backend Unit & Integration Tests
```bash
cd backend
pytest -v
```

### Frontend TypeScript & Production Build Verification
```bash
cd frontend
npm run build
```
