# Local Development & Database Migration Guide

## Prerequisites

- **Docker & Docker Compose** (recommended for PostgreSQL 16, Redis 7, and MinIO)
- **Python 3.12+** (if running backend outside Docker)
- **Node.js 22+** and `npm` (if running frontend outside Docker)

## 1. Environment Configuration

Copy the root template without committing secrets:

```bash
cp .env.example .env
```

- Never commit `.env`, `.env.*` (except `.env.example`), or private keys.
- Never place credentials in `VITE_*` frontend variables.

## 2. Running the Stack with Docker Compose

Start PostgreSQL, Redis, MinIO, the FastAPI backend (runs `alembic upgrade head` on startup), and the Vite frontend:

```bash
docker compose up --build
```

Services:
- Frontend: `http://localhost:5173`
- Backend API v1: `http://localhost:8000/api/v1`
- OpenAPI docs: `http://localhost:8000/api/v1/docs`
- MinIO Console: `http://localhost:9001`

## 3. Running Locally (Without Full Docker Stack)

### Backend

```bash
python -m venv .venv
# Linux/macOS: source .venv/bin/activate
# Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -e ".[dev]"
uvicorn backend.app.main:app --reload --host 0.0.0.0 --port 8000
```

### Frontend

```bash
cd frontend
npm install
npm run dev
```

*(On Windows PowerShell if `npm.ps1` is blocked by execution policy, use `npm.cmd`.)*

## 4. Database Migrations (Alembic)

Migrations live in `database/migrations/` and target `Base.metadata` in `backend/app/infrastructure/db/base.py`.

Apply all pending migrations:

```bash
alembic upgrade head
```

Create a new migration after updating SQLAlchemy models:

```bash
alembic revision --autogenerate -m "describe_change"
```

Review the generated migration file carefully for indexes, foreign keys, `NUMERIC(19,4)` money types, and RLS policies before committing.

Roll back one migration:

```bash
alembic downgrade -1
```

## 5. Quality Checks & Tests

### Backend
```bash
ruff check backend database
mypy backend
pytest
```

### Frontend
```bash
cd frontend
npm run typecheck
npm run lint
npm run test
npm run build
```
