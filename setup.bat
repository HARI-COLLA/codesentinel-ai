@echo off
REM CodeSentinel AI — Windows development setup
setlocal EnableDelayedExpansion

echo.
echo 🚀  CodeSentinel AI — development setup
echo ==========================================

REM ── Prerequisites ─────────────────────────────────────────────────────────
where python >nul 2>&1 || (echo [ERROR] Python not found && exit /b 1)
where node   >nul 2>&1 || (echo [ERROR] Node.js not found && exit /b 1)
where npm    >nul 2>&1 || (echo [ERROR] npm not found && exit /b 1)
echo [OK] Prerequisites found

REM ── Backend ───────────────────────────────────────────────────────────────
echo.
echo Setting up backend...

cd backend

if not exist venv (
    python -m venv venv
    echo [OK] Virtual environment created
)

call venv\Scripts\activate.bat
pip install --upgrade pip -q
pip install -r requirements.txt -q
echo [OK] Python dependencies installed

if not exist .env (
    copy ..\\.env.example .env
    echo [WARN] Created backend\.env from template — edit it before starting!
)

cd ..

REM ── Frontend ──────────────────────────────────────────────────────────────
echo.
echo Setting up frontend...
cd frontend
npm ci --silent
echo [OK] Node dependencies installed
cd ..

REM ── Done ──────────────────────────────────────────────────────────────────
echo.
echo ==========================================
echo [OK] Setup complete!
echo.
echo Start development servers (each in its own terminal):
echo.
echo   Terminal 1 — Backend:
echo     cd backend ^&^& venv\Scripts\activate ^&^& uvicorn app.main:app --reload
echo.
echo   Terminal 2 — Frontend:
echo     cd frontend ^&^& npm run dev
echo.
echo   Terminal 3 — Celery worker:
echo     cd backend ^&^& venv\Scripts\activate ^&^& celery -A app.workers.celery_app worker --loglevel=info
echo.
echo URLs:
echo   Frontend  -^> http://localhost:3000
echo   API       -^> http://localhost:8000
echo   API docs  -^> http://localhost:8000/docs
echo.
echo Or run with Docker Compose:
echo   docker compose -f docker-compose.yml -f docker-compose.dev.yml up --build
echo.
