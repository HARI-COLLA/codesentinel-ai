#!/usr/bin/env bash
# CodeSentinel AI — local development setup (Linux / macOS)
set -e

GREEN='\033[0;32m'; YELLOW='\033[1;33m'; RED='\033[0;31m'; NC='\033[0m'
info()  { echo -e "${GREEN}✅  $*${NC}"; }
warn()  { echo -e "${YELLOW}⚠️   $*${NC}"; }
error() { echo -e "${RED}❌  $*${NC}"; exit 1; }

echo ""
echo "🚀  CodeSentinel AI — development setup"
echo "========================================"

# ── Prerequisites ─────────────────────────────────────────────────────────────
for cmd in docker python3 node npm; do
  command -v "$cmd" &>/dev/null || error "$cmd not found. Please install it."
  info "$cmd found"
done

# ── Backend ───────────────────────────────────────────────────────────────────
echo ""
echo "📦  Setting up backend …"

cd backend

if [ ! -d venv ]; then
  python3 -m venv venv
  info "Virtual environment created"
fi

# shellcheck source=/dev/null
source venv/bin/activate
pip install --upgrade pip -q
pip install -r requirements.txt -q
info "Python dependencies installed"

if [ ! -f .env ]; then
  cp ../.env.example .env
  warn ".env created from template — edit backend/.env before starting"
fi

cd ..

# ── Frontend ──────────────────────────────────────────────────────────────────
echo ""
echo "🎨  Setting up frontend …"

cd frontend
npm ci --silent
info "Node dependencies installed"
cd ..

# ── Infrastructure ────────────────────────────────────────────────────────────
echo ""
echo "🐳  Starting Postgres + Redis …"
docker compose up -d postgres redis
echo "   Waiting 10 s for services …"
sleep 10

# ── Migrations ────────────────────────────────────────────────────────────────
echo ""
echo "🗄️   Running database migrations …"
cd backend
source venv/bin/activate
export $(grep -v '^#' .env | xargs) 2>/dev/null || true
alembic upgrade head
info "Migrations complete"
cd ..

# ── Done ──────────────────────────────────────────────────────────────────────
echo ""
echo "========================================"
info "Setup complete!"
echo ""
echo "Start development servers:"
echo ""
echo "  # Terminal 1 — backend (auto-reload)"
echo "  cd backend && source venv/bin/activate && uvicorn app.main:app --reload"
echo ""
echo "  # Terminal 2 — frontend (HMR)"
echo "  cd frontend && npm run dev"
echo ""
echo "  # Terminal 3 — Celery worker"
echo "  cd backend && source venv/bin/activate && celery -A app.workers.celery_app worker --loglevel=info"
echo ""
echo "URLs:"
echo "  Frontend  → http://localhost:3000"
echo "  API       → http://localhost:8000"
echo "  API docs  → http://localhost:8000/docs"
echo ""
echo "Or run everything in Docker:"
echo "  docker compose -f docker-compose.yml -f docker-compose.dev.yml up --build"
echo ""
