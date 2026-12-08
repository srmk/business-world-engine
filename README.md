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

## Getting Started

### 1. Environment Configuration
Copy `.env.example` to `.env` (optional for local defaults—deterministic fallback mode works without a Gemini key):
```bash
cp .env.example .env
```
To enable live Gemini calls on the backend, set `GEMINI_API_KEY` in `.env` (never prefix with `VITE_`).

### 2. Run Backend (FastAPI + SQLite)
```bash
python -m venv .venv
# Windows PowerShell: .venv\Scripts\Activate.ps1
# Linux/macOS: source .venv/bin/activate
pip install -e ".[dev]"
alembic upgrade head
uvicorn backend.app.main:app --reload --host 127.0.0.1 --port 8000
```
- **API Liveness**: `http://127.0.0.1:8000/api/v1/health`
- **API Readiness**: `http://127.0.0.1:8000/api/v1/health/ready`
- **OpenAPI Docs**: `http://127.0.0.1:8000/api/v1/docs`

### 3. Run Frontend (React + Vite)
```bash
cd frontend
npm install
npm run dev
```
Open `http://localhost:5173` (Vite proxies `/api` to `http://127.0.0.1:8000`).

---

## Verification Commands

- **Backend tests, lint, typecheck**:
  ```bash
  pytest
  ruff check backend/app
  mypy backend/app
  ```
- **Frontend typecheck, lint, tests, build**:
  ```bash
  cd frontend
  npm run typecheck
  npm run lint
  npm run test
  npm run build
  ```
