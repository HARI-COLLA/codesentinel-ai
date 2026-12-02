# CodeSentinel AI 🛡️

> Enterprise-grade AI-powered GitHub code review platform.  
> Every pull request gets automatic static analysis (Semgrep + Bandit + Ruff) **plus** an AI review (Groq — free tier).

---

## ✨ Features

| Area | What it does |
|------|-------------|
| **Static Analysis** | Semgrep, Bandit, Ruff — runs on every PR push |
| **AI Review** | Groq LLM (`openai/gpt-oss-120b`) — security, bugs, performance, style |
| **GitHub Integration** | Webhook-triggered, posts inline comments on the PR diff |
| **Dashboard** | React SPA — findings, severity charts, analytics, feedback |
| **Deduplication** | Multi-tool and cross-review finding dedup |
| **Feedback loop** | Mark findings valid / false-positive to track AI accuracy |
| **Free to run** | Groq free tier, Railway / Render / Vercel free tiers |

---

## 🚀 Quick start (local dev)

### Prerequisites
- Python 3.12+
- Node 20+
- Docker + Docker Compose (for Postgres & Redis)

### 1. Clone & setup

```bash
git clone https://github.com/your-org/codesentinel-ai
cd codesentinel-ai

# Linux / macOS
bash setup.sh

# Windows
setup.bat
```

### 2. Configure

Edit `backend/.env`:

```env
LLM_PROVIDER=groq
LLM_API_KEY=gsk_...          # get a free key at console.groq.com
LLM_MODEL=openai/gpt-oss-120b
SECRET_KEY=change-me-in-production

# GitHub App (optional for local dev — reviews still run, just not posted)
# GITHUB_APP_ID=...
# GITHUB_APP_PRIVATE_KEY=...
# GITHUB_WEBHOOK_SECRET=...
```

### 3. Start servers

```bash
# Terminal 1 — API
cd backend && source venv/bin/activate   # Windows: venv\Scripts\activate
uvicorn app.main:app --reload

# Terminal 2 — Frontend
cd frontend && npm run dev

# Terminal 3 — Celery worker
cd backend && celery -A app.workers.celery_app worker --loglevel=info
```

Open **http://localhost:3000** — register an account, connect a repository, done.

---

## 🐳 Docker (all-in-one)

```bash
# Production stack
docker compose up --build

# Development stack (live reload + dev tools)
docker compose -f docker-compose.yml -f docker-compose.dev.yml up --build
```

| Service | URL |
|---------|-----|
| Frontend | http://localhost:80 |
| API | http://localhost:8000 |
| API docs | http://localhost:8000/docs |
| PGAdmin (dev) | http://localhost:5050 |
| Redis UI (dev) | http://localhost:8081 |

---

## ☁️ Free-tier deployment

### Option A — Railway (backend) + Vercel (frontend)

**Backend on Railway** (~2 min):
1. [railway.app](https://railway.app) → New Project → Deploy from GitHub
2. Add Postgres and Redis plugins (auto-injects `DATABASE_URL`, `REDIS_URL`)
3. Set env vars: `SECRET_KEY`, `LLM_PROVIDER=groq`, `LLM_API_KEY`
4. Railway reads `infrastructure/railway/railway.toml`

**Frontend on Vercel** (~1 min):
1. [vercel.com](https://vercel.com) → Import Git Repository → select `frontend/`
2. Build command: `npm run build`  |  Output dir: `dist`
3. Add env var `VITE_API_URL=https://your-railway-backend.up.railway.app`

### Option B — Render (backend + frontend + DB)

1. [render.com](https://render.com) → New Blueprint
2. Point to this repo — Render reads `infrastructure/render/render.yaml`
3. Set `LLM_API_KEY` manually in the dashboard (marked `sync: false`)

---

## 🏗️ Architecture

```
┌─────────────────────────────────────────────────────────┐
│  GitHub                                                  │
│  PR opened / pushed  ──webhook──►  FastAPI webhook       │
│                                        │                 │
│  ◄── inline comments                   ▼                 │
│       (via GitHub API)           Celery worker           │
│                                  ┌─────┴──────┐         │
│                                  │  Static    │  AI      │
│                                  │  analysis  │  review  │
│                                  │  Semgrep   │  Groq    │
│                                  │  Bandit    │  LLM     │
│                                  │  Ruff      │          │
│                                  └─────┬──────┘         │
│                                        │                 │
│  React Dashboard  ◄── REST API ◄── PostgreSQL            │
└─────────────────────────────────────────────────────────┘
```

**Stack:**
- **Backend** — FastAPI, SQLAlchemy async, Celery, asyncpg
- **AI** — Groq (OpenAI-compatible), fallback to local mock
- **Static analysis** — Semgrep 1.x, Bandit 1.9, Ruff 0.17
- **Frontend** — React 18, Vite, Tailwind CSS, TanStack Query, Recharts
- **Storage** — PostgreSQL 16, Redis 7

---

## 📂 Project structure

```
codesentinel-ai/
├── backend/
│   ├── app/
│   │   ├── ai/            # LLM client, prompts, pipeline, evaluation
│   │   ├── analyzers/     # Semgrep, Bandit, Ruff wrappers
│   │   ├── api/v1/        # FastAPI routers
│   │   ├── models/        # SQLAlchemy models
│   │   ├── services/      # Business logic, GitHub poster
│   │   └── workers/       # Celery tasks + beat schedules
│   ├── migrations/        # Alembic versions
│   ├── scripts/           # Test scripts + evaluation runner
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── components/    # Shared UI (FindingCard, badges, etc.)
│   │   ├── contexts/      # AuthContext
│   │   ├── hooks/         # useAuth, useTheme
│   │   ├── pages/         # Dashboard, Repositories, PRDetail, Analytics
│   │   ├── services/      # API client + per-domain services
│   │   └── types/         # TypeScript interfaces
│   └── nginx.conf
├── infrastructure/
│   ├── railway/           # railway.toml
│   └── render/            # render.yaml
├── .github/workflows/     # CI + deploy pipelines
├── docker-compose.yml     # Production stack
├── docker-compose.dev.yml # Development overrides
└── setup.sh / setup.bat   # One-command local setup
```

---

## 🧪 Running tests

```bash
cd backend

# AI pipeline smoke test (uses local mock — no API key needed)
python scripts/test_ai_pipeline.py

# Review poster unit tests
python scripts/test_review_poster.py

# Full integration test (uses live Groq — needs LLM_API_KEY)
python scripts/test_week5_integration.py

# AI quality evaluation (5 labeled code samples)
python scripts/run_ai_evaluation.py
```

---

## 🔑 Environment variables

| Variable | Required | Description |
|----------|----------|-------------|
| `DATABASE_URL` | ✅ | `postgresql+asyncpg://...` |
| `SECRET_KEY` | ✅ | JWT signing key (generate with `openssl rand -hex 32`) |
| `LLM_PROVIDER` | ✅ | `groq` / `openai` / `anthropic` / `local` |
| `LLM_API_KEY` | ✅ | Provider API key |
| `LLM_MODEL` | — | Default: `openai/gpt-oss-120b` (Groq) |
| `REDIS_URL` | ✅ | Celery broker + result backend |
| `GITHUB_APP_ID` | — | Required for auto-posting reviews to GitHub |
| `GITHUB_APP_PRIVATE_KEY` | — | PEM private key for GitHub App |
| `GITHUB_WEBHOOK_SECRET` | — | Webhook HMAC secret |
