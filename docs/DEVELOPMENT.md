# Local Development Guide

This guide covers a local run of the Business World Engine frontend and backend. For the technologies used, see the [README](../README.md#technology-stack).

## 1. Prerequisites

- **Windows:** PowerShell, Python 3.12+, Node.js 22+ (includes npm), and Git.
- **macOS/Linux:** Python 3.12+, Node.js 22+ (includes npm), and Git.
- **Database server:** None required for the standard local setup. The app uses SQLite.

Docker is not required for the SQLite local setup.

## 2. Get the code and configure the backend

Open a terminal in the repository root.

### Windows PowerShell

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
```

### macOS/Linux

```bash
test -f .env || cp .env.example .env
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
```

The root `.env` file is read by the backend and is ignored by Git. For a deterministic local experience without a Google AI key, set:

```dotenv
APP_ENV=local
DATABASE_URL=sqlite+aiosqlite:///./data/bwe.db
GEMINI_MODE=deterministic_fallback
GEMINI_API_KEY=
```

The example environment file already supplies the SQLite URL and local CORS origins. Never put `GEMINI_API_KEY` in a `VITE_*` variable or expose it to the frontend. Live Gemini calls are optional; add a valid key to the backend `.env` and set `GEMINI_MODE=live` only when you want to use them.

## 3. SQL database setup

The default local database is **SQLite**, a file-based SQL database:

- No PostgreSQL, MySQL, SQL Server, or database service needs to be installed or started.
- The Python dependencies install the async SQLite driver (`aiosqlite`).
- The database file is `data\bwe.db` on Windows (`data/bwe.db` on macOS/Linux).
- The backend creates the parent directory and initializes the schema on startup.
- UrbanStyle demo records are seeded on startup, so no SQL script or manual seed step is needed.

You may install [DB Browser for SQLite](https://sqlitebrowser.org/) if you want to inspect the database visually; it is optional and is not needed to run the application.

SQLAlchemy and Alembic are part of the backend stack. The current local app bootstrap uses SQLAlchemy metadata initialization; applying `alembic upgrade head` is not a prerequisite for a fresh local run. Migration scripts are under `database/migrations/` for database migration work.

> **PostgreSQL / Docker note:** `docker-compose.yml` describes a separate PostgreSQL, Redis, and MinIO topology. It is not required for local development and its PostgreSQL driver/URL setup does not match the standard SQLite dependencies and async connection configuration. Use the SQLite steps in this guide unless that Compose topology has been separately configured and validated.

## 4. Start the backend

Run this from the repository root in the first terminal.

### Windows PowerShell

```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.app.main:app --reload --host 127.0.0.1 --port 8000
```

### macOS/Linux

```bash
source .venv/bin/activate
python -m uvicorn backend.app.main:app --reload --host 127.0.0.1 --port 8000
```

Keep the terminal open. The first startup initializes the SQLite schema and seeds the UrbanStyle demo retailer and products.

Verify the API in a browser or another terminal:

- Liveness: `http://127.0.0.1:8000/api/v1/health`
- Readiness (includes database status): `http://127.0.0.1:8000/api/v1/health/ready`
- Interactive API documentation: `http://127.0.0.1:8000/api/v1/docs`

PowerShell health check:

```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/v1/health/ready
```

## 5. Install and start the frontend

Open a **second** terminal.

### Windows PowerShell

```powershell
Set-Location frontend
npm.cmd ci
npm.cmd run dev
```

### macOS/Linux

```bash
cd frontend
npm ci
npm run dev
```

Open `http://localhost:5173`. The Vite development server proxies API requests to `http://localhost:8000`; start the backend first. Choose **Explore UrbanStyle Demo** on the login screen to enter the seeded demo flow.

If PowerShell blocks the `npm.ps1` script, use `npm.cmd` as shown above. If you change the backend host or port, set `VITE_API_PROXY_TARGET` before starting Vite, for example:

```powershell
$env:VITE_API_PROXY_TARGET = "http://127.0.0.1:8001"
npm.cmd run dev
```

## 6. Run checks

From the repository root:

```powershell
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\ruff.exe check backend\app
```

From `frontend/`:

```powershell
npm.cmd run typecheck
npm.cmd run lint
npm.cmd test
npm.cmd run build
```

On macOS/Linux, use `python -m pytest`, `ruff check backend/app`, and `npm` in place of `npm.cmd`.

## 7. Stop the application

Press `Ctrl+C` in both terminals. The SQLite database is persistent between runs, so seeded and created records remain in `data\bwe.db`.
