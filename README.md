# Business World Engine

**Gemini-powered Autonomous Omnichannel Retail Simulation & Business Failure Prevention Platform.**

Business World Engine enables retailers to simulate autonomous customer and store-staff behavior across e-commerce and physical store channels before launching campaigns, promotions, pricing updates, or checkout changes. Gemini-powered autonomous shoppers interact with isolated simulated retailer systems while deterministic safety, financial risk, and verdict engines detect business-logic failures and compute a `LAUNCH BLOCKED`, `READY`, or `INCONCLUSIVE` launch gate.

---

## Architecture (Modular Monolith)

```text
React + TypeScript + Vite + Tailwind (frontend/)
        |  REST (/api/v1) + WebSocket/SSE
        v
FastAPI + AsyncIO Modular Monolith (backend/app/)
  ├── core/        Environment config, structured secret-redacting logs, JWT/Argon2, rate limits
  ├── database/    Async SQLite WAL engine, session lifecycle, Alembic migrations
  ├── ai/          Secure server-side Gemini config & client (google-genai) + deterministic fallback
  ├── events/      In-process AsyncIO pub/sub event bus
  ├── schemas/     Consistent ApiResponse / ErrorEnvelope Pydantic contracts
  └── domains/     retailers, products, inventory, pricing, promotions, loyalty,
                   orders, returns, agents, simulation, safety, risk, verdict, reporting
```

### Non-Negotiable Principles
1. **Modular Monolith**: Independently organized domain modules running in a single FastAPI + AsyncIO process backed by SQLite (WAL mode).
2. **Server-Side AI Isolation**: `GEMINI_API_KEY` is configured strictly on the server via `SecretStr` and is never exposed to React, logs, or API responses.
3. **Deterministic Safety & Verdict**: Money arithmetic uses `Decimal`; safety invariants, financial exposure estimates, and `LAUNCH BLOCKED` / `READY` / `INCONCLUSIVE` verdicts never delegate decisions to an LLM.
4. **Isolated Simulation Sandbox**: Virtual shoppers interact only with isolated Digital Twin services using allowlisted commands—never production retailer systems.

---

## Project Structure

```text
business-world-engine/
├── .env.example
├── .gitignore
├── AGENTS.md
├── README.md
├── alembic.ini
├── package.json
├── pyproject.toml
├── backend/
│   └── app/
│       ├── main.py              # FastAPI application entrypoint
│       ├── api/v1/              # Health, readiness, system status & versioned routes
│       ├── core/                # Settings, logging, exceptions, security, rate limiting
│       ├── database/            # Async SQLite WAL engine & Alembic helpers
│       ├── ai/                  # Secure Gemini config/client + prompts/agents/tools
│       ├── domains/             # 14 retail, simulation, safety, risk, verdict domains
│       ├── events/              # AsyncIO pub/sub event bus
│       ├── models/              # Central ORM registry
│       ├── schemas/             # Shared API envelope & health Pydantic schemas
│       ├── services/            # Cross-domain application services
│       └── tests/               # Backend pytest suite
├── database/migrations/         # Alembic migration scripts
├── docs/                        # Architecture transformation & design specs
└── frontend/
    └── src/
        ├── app/                 # App root & React Query providers
        ├── components/          # Reusable UI primitives & status components
        ├── layouts/             # Application shell & navigation
        ├── pages/               # Route pages
        ├── features/            # dashboard, campaigns, simulations, shoppers, findings, reports
        ├── services/            # Typed REST API client (no silent mock fallbacks)
        ├── hooks/               # TanStack Query hooks
        ├── types/               # TypeScript API contracts
        └── utils/               # Formatting & className helpers
```

---

## Technology Stack

- **Frontend:** React 18, TypeScript, Vite, Tailwind CSS, React Router, TanStack Query.
- **Backend:** Python 3.12+, FastAPI, Uvicorn, Pydantic 2, SQLAlchemy 2 (async).
- **Local SQL database:** SQLite with WAL mode, accessed through `aiosqlite`. Alembic migration files are also included.
- **AI:** Google Gemini through the server-side `google-genai` integration. Deterministic fallback mode is available without an API key.
- **Testing and quality:** Pytest and Ruff for Python; Vitest, ESLint, TypeScript, and Vite build for the frontend.

## Local Quick Start (Windows PowerShell)

The normal local setup uses SQLite. **You do not need to install PostgreSQL, MySQL, SQL Server, Docker, or a separate SQLite server.** SQLite is a file-based database; Python dependencies install its async driver, and the backend creates the database and UrbanStyle demo data on startup.

### Prerequisites

- Python 3.12+
- Node.js 22+ (includes npm)
- Git

### 1. Open the repository root and configure the backend

Run these commands from the repository root:

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
```

For a local run without a Gemini API key, set these values in `.env`:

```dotenv
GEMINI_MODE=deterministic_fallback
GEMINI_API_KEY=
DATABASE_URL=sqlite+aiosqlite:///./data/bwe.db
```

The SQLite database is created at `data\bwe.db` when the backend starts. On startup, the app creates the schema and seeds the UrbanStyle demo retailer and products. A separate SQL server install or manual database creation is not required. A SQLite viewer such as [DB Browser for SQLite](https://sqlitebrowser.org/) is optional.

### 2. Start the backend

Open a PowerShell terminal at the repository root and run:

```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.app.main:app --reload --host 127.0.0.1 --port 8000
```

Keep this terminal open. Check the service:

```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/v1/health
Invoke-RestMethod http://127.0.0.1:8000/api/v1/health/ready
```

- API base: `http://127.0.0.1:8000/api/v1`
- Interactive API docs: `http://127.0.0.1:8000/api/v1/docs`

### 3. Install and start the frontend

Open a **second** PowerShell terminal:

```powershell
Set-Location frontend
npm.cmd ci
npm.cmd run dev
```

Open `http://localhost:5173`. Vite serves the React app and proxies `/api` requests to `http://localhost:8000`. Use **Explore UrbanStyle Demo** on the login screen to enter the seeded demo flow.

### 4. Optional Gemini setup

Gemini is configured on the backend only. To use live Gemini features, add your key to the root `.env` file and select the desired mode:

```dotenv
GEMINI_MODE=live
GEMINI_API_KEY=your-server-side-key
```

Never put `GEMINI_API_KEY` in a `VITE_*` variable or frontend file. Keep the key out of source control and logs.

### Database and migrations

The standard local database is SQLite at `data\bwe.db`. The app currently initializes the local schema with SQLAlchemy and seeds demo data during backend startup; manual SQL installation and a separate `alembic upgrade head` step are not part of the normal fresh-install flow. Alembic scripts under `database/migrations/` are available for migration work.

The checked-in Docker Compose topology is a separate PostgreSQL/Redis/MinIO setup, not required for this SQLite quick start. Its PostgreSQL driver/URL configuration differs from the standard local dependencies; use the documented SQLite flow unless you have separately configured and validated that topology.

### Stop and restart

Press `Ctrl+C` in each terminal to stop the backend and frontend. Restart them in the same order: backend first, then frontend. The SQLite database and demo data persist between runs.

## Verification Commands

Run from the repository root unless noted:

```powershell
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\ruff.exe check backend\app
```

Frontend checks:

```powershell
Set-Location frontend
npm.cmd run typecheck
npm.cmd run lint
npm.cmd test
npm.cmd run build
```

For additional setup notes and troubleshooting, see [docs/DEVELOPMENT.md](./docs/DEVELOPMENT.md).
