# Architecture Transformation Blueprint — Business World Engine

> **Status:** Architecture Preparation Complete (Pre-Implementation Baseline)
> **Style:** Modular Monolith (FastAPI + AsyncIO + SQLite + Google Gemini API + React/TypeScript)

This document captures the full repository audit and architectural transformation plan for evolving **Business World Engine** from a multi-container Claude-batch/Redis prototype into a **Gemini-powered Autonomous Omnichannel Retail Simulation & Business Failure Prevention Platform**.

---

## 1. Existing Architecture Assessment

### 1.1 Repository & Runtime Topology Today

The current repository is a monorepo containing five Python packages (`backend/`, `simulation/`, `ai/`, `integrations/`, `database/`) and a Vite/React frontend (`frontend/`):

- **Backend API (`backend/app/`)**: FastAPI modular monolith with 15 domain modules (`identity`, `tenants`, `businesses`, `locations`, `channels`, `integrations`, `canonical_data`, `configurations`, `campaigns`, `personas`, `scenarios`, `digital_twin`, `simulations`, `findings`, `readiness`, `reports`) under `/api/v1`.
- **Database & Queue (`backend/app/infrastructure/`, `database/migrations/`)**: SQLAlchemy 2.0 + 11 Alembic migrations (`0001_baseline`–`0011_phase11_reports`), configured primarily for PostgreSQL 16 (`psycopg`), Redis 7 (`RedisSimulationQueue`), and MinIO/local disk (`LocalObjectStorage`). SQLite is partially supported in `DatabaseManager` and `TransactionEngine` (`BEGIN IMMEDIATE` + `PRAGMA busy_timeout = 5000`).
- **AI Layer (`ai/`)**: Abstract `AIProvider` (`ai/providers/base.py`) implemented by `ClaudeAIProvider` (`ai/providers/claude.py` calling `https://api.anthropic.com/v1/messages` via `httpx`) and offline deterministic fixture providers (`DeterministicFixtureProvider`, `DeterministicScenarioProvider`, `DeterministicRootCauseProvider`). AI is currently used only for **batch** persona/scenario generation and post-hoc root-cause notes.
- **Simulation Runtime (`simulation/`, `backend/app/workers/`)**: Synchronous, thread-based `SimulationWorker` and `VirtualActorRunner` pulling jobs from Redis (`LPUSH`/`BRPOP`) and executing static, pre-authored `ScenarioPayload` step lists using `ThreadPoolExecutor` and `threading.Barrier`. Live streaming (`GET /api/v1/simulations/{run_id}/stream`) uses synchronous `StreamingResponse` polling SQL with `time.sleep`.
- **Deterministic Core (`simulation/transactions/`, `simulation/invariants/`, `backend/app/modules/findings/`, `backend/app/modules/readiness/`)**:
  - `TransactionEngine` + `inventory_ops.py` + `policy.py`: `Decimal` arithmetic (`ROUND_HALF_UP`), atomic inventory reservation/checkout, promotion/coupon application, returns, refunds, loyalty points, and `TwinTraceEvent` audit logging.
  - `InvariantAuditor`: 17 deterministic evaluators (`INV_PRICE_FLOOR`, `INV_MARGIN_FLOOR`, `INV_DISCOUNT_LIMIT`, `INV_CHANNEL_PRICE_POLICY`, `INV_PROMO_STACKING`, `INV_COUPON_SINGLE_USE_ATOMIC`, `INV_COUPON_VALIDITY`, `INV_STOCK_NON_NEGATIVE`, `INV_SINGLE_UNIT_NO_OVERSELL`, `INV_RESERVATION_EXPIRY`, `INV_DUPLICATE_CMD_IDEMPOTENT`, `INV_REFUND_ELIGIBLE_AMOUNT`, `INV_DUPLICATE_REFUND_IDEMPOTENT`, `INV_RETURN_ELIGIBLE_QTY`, `INV_LOYALTY_REVERSAL_CONSISTENT`, `INV_ORDER_STATE_TRANSITION`, `INV_FAILED_CHECKOUT_NO_RESERVATION`).
  - `estimate_finding_exposure()` + `enrich_findings_for_audit()`: Deterministic financial exposure estimation with formulas, assumptions, uncertainty ratings, and tenant novelty (`NEW_FOR_TENANT`, `REGRESSION`, `KNOWN`).
  - `ReadinessService`: Deterministic, LLM-free launch gate returning `READY`, `BLOCKED`, or `INCONCLUSIVE`.
- **Frontend (`frontend/`)**: React 18, TypeScript 5.7, Vite 5, Tailwind CSS 3.4, TanStack Query v5, React Router v7 across 11 pages (`SystemStatusPage`, `OnboardingPage`, `BusinessProfilePage`, `TeamManagementPage`, `IntegrationsPage`, `BusinessConfigurationPage`, `CustomerStudioPage`, `ScenariosPage`, `SimulationsPage`, `FindingsReadinessPage`, `ReportsPage`).

### 1.2 Component Classification

#### Reusable Assets (Preserve & Refactor Into Target Architecture)
| Asset | Location | Value in New Platform |
|---|---|---|
| Deterministic Transaction & Policy Math | `simulation/transactions/engine.py`, `inventory_ops.py`, `policy.py` | Core Retail Simulation Services (omnichannel cart, checkout, POS, promo, refund, loyalty, `Decimal` math) |
| Digital Twin State & Models | `simulation/digital_twin/models.py`, `manager.py` | Isolated sandbox state (`Twin*` tables), snapshot hydration, deterministic reset, state hashing |
| 17 Deterministic Invariants | `simulation/invariants/auditor.py`, `evaluators_*.py`, `types.py` | Core of the **Deterministic Business Safety Engine** |
| Exposure & Lifecycle Engine | `backend/app/modules/findings/exposure.py`, `lifecycle.py` | Core of the **Financial Risk Engine** |
| Deterministic Verdict Gate | `backend/app/modules/readiness/service.py` | Core of the **Verdict Engine** (`LAUNCH BLOCKED` / `READY` / `INCONCLUSIVE`) |
| Command Allowlist & Schemas | `simulation/commands/schemas.py`, `ai/schemas/` | Action allowlist + Pydantic validation gates for Gemini tool/action proposals |
| Business Config & Versioning | `backend/app/modules/configurations/` | Immutable policy versions, margin floors, stacking rules, channel overrides |
| Security, Logging & Tenant Isolation | `backend/app/core/logging.py`, `middleware.py`, `modules/identity/`, `modules/tenants/` | Secret redaction, correlation IDs, Argon2/JWT auth, RBAC, audit logs |
| Safe File Import & UI Primitives | `integrations/file_import/safety.py`, `frontend/src/components/ui/` | Zip-bomb/UTF-8 guards and Tailwind UI component primitives |

#### Obsolete Components (Replace)
- `ai/providers/claude.py`: Anthropic Claude REST client replaced by **Google Gemini API** (`google-genai` SDK) + structured Gemini agent/explainer adapters.
- `backend/app/workers/queue.py` & `backend/app/workers/main.py` & `docker-compose.yml` Redis/Postgres/MinIO mandatory infra: Replaced by in-process **AsyncIO simulation orchestration** and **SQLite** (WAL mode) persistence for the modular monolith prototype.
- `backend/app/modules/simulations/routes.py` synchronous `time.sleep` SSE polling loop: Replaced by async **WebSocket** (and/or async SSE) pushed directly from an in-process `asyncio.Queue` event bus.
- Static batch-only `VirtualActorRunner` (`simulation/actors/runner.py`) as the primary simulation driver: Replaced by **Autonomous Agent Runtime** where Gemini-powered shopper agents observe live Digital Twin state and iteratively choose allowlisted actions across ecommerce & physical store POS channels (while optionally keeping scripted replay for deterministic CI regression).
- `frontend/src/api/mockRouter.ts` & `frontend/src/api/mockLenskartData.ts` (2,037 lines of client-side fake backend + fake simulation engine): Replace with real FastAPI + SQLite seeded demo workspace (`seed_demo` on the backend) and clean typed API/WebSocket clients.

#### Conflicting Features (Must Resolve)
1. **Silent Client-Side Error Masking (`frontend/src/api/client.ts`)**: Non-test mode catches HTTP errors (401/403/500) and network failures and silently invokes `routeMockRequest()`, hiding backend errors and auth failures.
2. **Client-Side Auto-Fake-Auth (`frontend/src/features/auth/AuthContext.tsx`)**: Falls back to `MOCK_LENSKART_USER` on login/session failure in non-test mode.
3. **Browser-Local Simulation Engine (`lenskartEngine` in `mockLenskartData.ts`)**: Simulates runs and always returns `READY` in `LenskartIntegration.test.tsx`, directly conflicting with real server-side Gemini autonomous runs and deterministic failure detection.
4. **Hardcoded `/health/ready` Dependency on Postgres + Redis (`backend/app/api/v1/health.py`)**: Returns `503` without Redis/Postgres, whereas the target prototype uses SQLite + AsyncIO.
5. **Cloudflare Static-Only Deployment (`wrangler.toml`, `.github/workflows/deploy-frontend.yml`)**: Assumes the React bundle can function standalone without a Python backend.

### 1.3 Security Risks, Exposed Secrets & Unnecessary Dependencies

1. **Exposed Hardcoded Credential in Frontend Bundle (`CRITICAL`)**:
   - `frontend/src/features/auth/LoginPage.tsx` (lines 19 and 36) embeds `"LenskartDevPass2026!"` in client-side state and click handlers. Must be removed completely (violates `AGENTS.md` rule 14).
2. **Client-Side Auth Bypass Fallback (`HIGH`)**:
   - `frontend/src/api/client.ts` & `AuthContext.tsx` treat backend `401`/`500` as triggers to load a mock `retail_operator` session.
3. **Untrusted `X-Forwarded-For` Rate Limit Key (`MEDIUM`)**:
   - `backend/app/core/rate_limit.py` trusts `X-Forwarded-For` unconditionally without a trusted-proxy check, allowing client IP spoofing.
4. **Tracked Temporary & Binary Artifacts in Root (`LOW`)**:
   - `~$oblem Aanalysis Started Here.docx` (Word lock temp file) and `Problem Aanalysis Started Here.docx` are tracked in Git.
5. **Unnecessary Dependencies for Prototype Stack**:
   - Python: `psycopg[binary]`, `redis` (unneeded when standardizing on SQLite + in-process AsyncIO).
   - Environment/Config: `ANTHROPIC_API_KEY`, `ANTHROPIC_MODEL`, `S3_*`, `REDIS_*`, `POSTGRES_*` clutter `.env.example` and `Settings`.
6. **Current Local Verification Baseline (Observed)**:
   - `frontend`: `tsc -b --noEmit` passes (exit code 0); `vitest run` passes (`14` files, `34` tests).
   - `backend`: No local `.venv` or global `pytest`/`ruff`/`mypy` installed yet (system Python is `3.13.1`, Node is `v22.13.0`).

---

## 2. New Architecture Proposal (Modular Monolith)

The platform will operate as a **single-process FastAPI + AsyncIO Modular Monolith** backed by **SQLite (WAL mode)**, **Google Gemini API**, and a **React + TypeScript + Tailwind Dashboard** receiving live updates over **WebSocket** (with SSE fallback if desired).

```text
+-----------------------------------------------------------------------------------+
|                        React + TypeScript + Vite + Tailwind                       |
|  Campaign Studio | Twin Sandbox | Live Swarm Console (WS) | Risk & Verdict Gate   |
+-----------------------------------------+-----------------------------------------+
                                          | REST (/api/v1) + WebSocket (/ws/runs/{id})
+-----------------------------------------v-----------------------------------------+
|                     FastAPI Application + AsyncIO Event Bus                       |
|  Auth/Tenant Context | Simulation Orchestrator | Live Stream Hub | Verdict API    |
+-------+-------------------------+-------------------------+-----------------------+
        |                         |                         |
        v                         v                         v
+--------------------+  +----------------------+  +---------------------------------+
| Gemini Intelligence|  | Autonomous Agent     |  | Retail Simulation Services      |
| Layer              |  | Runtime (AsyncIO)    |  | (Digital Twin Sandbox)          |
| - Persona/Goal Gen |  | - Shopper Agent Loop |  | - Ecommerce Service (WEB/APP)   |
| - Action Policy    |  | - POS Staff Agents   |  | - Physical Store POS Service    |
| - Step Decision    |  | - Concurrency Waves  |  | - Shared Inventory & Lock Mgr   |
| - Root-Cause Notes |  | - Command Allowlist  |  | - Promo, Pricing & Loyalty Svc  |
| - Offline Fixture  |  | - Budget & TTL Caps  |  | - Returns & Refunds Svc         |
+--------------------+  +----------+-----------+  +----------------+----------------+
                                   | allowlisted commands only     |
                                   +-------------------------------+
                                                   |
                                                   v (immutable trace + state)
+-----------------------------------------------------------------------------------+
|                        Deterministic Verification & Verdict                       |
|                                                                                   |
|  +-------------------------------+   +----------------------+   +---------------+ |
|  | Deterministic Safety Engine   |-->| Financial Risk Engine|-->| Verdict Engine| |
|  | - 17+ Invariant Evaluators    |   | - Exposure Formulas  |   | - LAUNCH      | |
|  | - Race / Oversell / Margin    |   | - Margin Bleed       |   |   BLOCKED     | |
|  | - Promo Stacking / Refunds    |   | - Confidence/Bounds  |   | - READY       | |
|  +-------------------------------+   +----------------------+   | - INCONCLUSIVE| |
|                                                                 +---------------+ |
+-----------------------------------------+-----------------------------------------+
                                          |
                                          v
                              SQLite Database (WAL Mode)
```

### Layer Responsibilities & Non-Negotiable Boundaries

1. **Gemini Intelligence Layer (`backend/app/modules/gemini/` or `ai/`)**:
   - Uses official `google-genai` SDK (`GEMINI_API_KEY`, default e.g. `gemini-2.5-flash`) with strict JSON schema output (`response_schema` / Pydantic validation).
   - Responsibilities:
     1. Parse plain-English campaign briefs & business policies into structured shopper cohorts/goals (`PersonaCohort`, `CampaignRules`).
     2. Drive autonomous shopper decision steps: given sanitized, tenant-scoped **observation** (catalog SKUs, channel prices, cart state, stock availability, active promos/coupons, loyalty balance) + persona goals, propose the **next allowlisted command** + rationale.
     3. Generate evidence-grounded root-cause explanations and remediation options for already-verified findings (strictly citing existing `trace_id`s).
   - Includes a `DeterministicFallbackProvider` implementing the same async interface so unit/integration tests and offline demos run deterministically with zero external API calls.

2. **Autonomous Agent Runtime (`backend/app/modules/agent_runtime/`)**:
   - AsyncIO task coordinator (`asyncio.TaskGroup` / bounded `asyncio.Semaphore`) running concurrent virtual shopper & store-staff agents inside a `SimulationRun`.
   - Enforces hard safety & cost caps per run: `max_agents`, `max_steps_per_agent`, `max_total_steps`, `max_gemini_calls`, `max_duration_seconds`, and `seed`.
   - Supports **burst/race barriers** (`asyncio.Barrier`) so e-commerce shoppers and POS store agents can collide concurrently on the last inventory unit or single-use coupon.
   - Validates every Gemini-proposed action through the **Command Allowlist + Precondition Validator** before dispatching to Retail Simulation Services. Never executes arbitrary code or external URLs.
   - Publishes structured step events (`agent.thought`, `command.executed`, `invariant.alert`, `run.progress`, `verdict.ready`) to the in-process WebSocket/SSE Event Bus.

3. **Retail Simulation Services (`backend/app/modules/retail_twin/`)**:
   - Wraps and evolves `simulation/digital_twin/` + `simulation/transactions/` into clean, async-compatible domain services representing isolated retailer channels:
     - **Ecommerce Storefront Service** (`WEB`, `MOBILE_APP`): browse, view product, cart, apply coupon, redeem loyalty, reserve stock, online checkout.
     - **Physical Store POS Service** (`POS_STORE`): in-store stock lookup, POS checkout, BOPIS/cross-channel return, POS refund.
     - **Shared Inventory, Pricing, Promotion & Loyalty Core**: `Decimal`-precision pricing/margin math, configurable concurrency control (`atomic` vs `unprotected_demo` to demonstrate real race bugs), and immutable `TwinTraceEvent` ledger.
   - All writes go exclusively to the isolated SQLite Digital Twin tables—never to production systems.

4. **Deterministic Business Safety Engine (`backend/app/modules/safety_engine/`)**:
   - Evolves `simulation/invariants/` (17 deterministic evaluators + new cross-channel ecommerce-vs-POS invariants).
   - Evaluates twin state and trace history with **zero LLM involvement**.
   - Outputs `PASS`, `FAIL`, `UNVERIFIED`, `NOT_APPLICABLE`, or `ERROR` with exact `entity_references` and `evidence_trace_ids`.

5. **Financial Risk Engine (`backend/app/modules/financial_risk/`)**:
   - Evolves `backend/app/modules/findings/exposure.py` & `lifecycle.py`.
   - Computes deterministic `Decimal` estimated financial exposure per violation and aggregated across the simulation run:
     - Margin bleed (`max(0, floor_price - net_paid_price) * qty`)
     - Oversell fulfillment/cancellation cost (`oversold_units * unit_selling_price`)
     - Coupon/promo abuse leakage & duplicate/excess refund exposure
   - Always tags values with `is_estimate: true`, explicit formula, assumptions, and uncertainty bounds—never reported as realized loss.

6. **Verdict Engine (`backend/app/modules/verdict/`)**:
   - Evolves `backend/app/modules/readiness/service.py`.
   - Purely deterministic gate (zero LLM decision-making):
     - **`LAUNCH BLOCKED`**: Any open/unresolved critical, high, or medium invariant violation (`FAIL`) or blocking safety breach.
     - **`INCONCLUSIVE`**: Zero blocking failures, but incomplete data (`missing cost_basis`), `UNVERIFIED`/`ERROR` invariants, failed agent runs, `0` executed transactions, or missing channel coverage (e.g., ecommerce tested but POS untested).
     - **`READY`**: All targeted channels/scenarios exercised, zero blocking violations, zero unverified checks.

7. **React Dashboard (`frontend/`)**:
   - Streamlined around the failure-prevention product flow:
     1. **Command Center / Overview**: Latest simulation verdict badge (`LAUNCH BLOCKED` / `READY` / `INCONCLUSIVE`), financial exposure summary, channel health.
     2. **Campaign & Safety Policy Studio**: Configure campaign rules, pricing/margin floors, coupon stacking, inventory locking mode, and ecommerce + POS store channels (including pre-seeded retail demo dataset loaded from SQLite backend).
     3. **Autonomous Shopper Swarm & Live Monitor**: Launch Gemini-powered autonomous shoppers (adversarial + normal), watch real-time WebSocket feed of shopper observations, decisions, ecommerce/POS actions, and live invariant alerts.
     4. **Failures, Exposure & Trace Replay**: Inspect failed invariants, exact `state_before`/`state_after` diffs, financial exposure breakdown, Gemini root-cause explanation, and 1-click isolated retest after policy fix.
     5. **Launch Verdict & Exportable Audit Report**: Immutable readiness decision (`LAUNCH BLOCKED` vs `READY`) with downloadable JSON/CSV/PDF evidence report.

---

## 3. Recommended Folder Structure

Keeping a strict **modular monolith** without creating empty placeholder files prematurely:

```text
business-world-engine/
├── AGENTS.md
├── README.md
├── pyproject.toml
├── alembic.ini
├── .env.example
├── docs/
│   ├── ARCHITECTURE_TRANSFORMATION.md   <-- This blueprint
│   └── ... (existing design docs updated as slices land)
│
├── backend/
│   ├── app/
│   │   ├── main.py                        # FastAPI app + AsyncIO lifespan + WS/REST routers
│   │   ├── core/                          # Config (Gemini, SQLite), logging, security headers, errors
│   │   ├── infrastructure/
│   │   │   ├── db/                        # Async/Sync SQLite WAL engine, Base, session helpers
│   │   │   ├── events/                    # In-process AsyncIO pub/sub hub for WebSocket/SSE
│   │   │   └── storage/                   # Local artifact storage (PDF/CSV/JSON reports)
│   │   ├── api/
│   │   │   ├── v1/                        # Versioned REST endpoints
│   │   │   └── ws/                        # WebSocket endpoints (/ws/simulations/{run_id})
│   │   └── modules/
│   │       ├── identity_tenants/          # Auth (JWT/Argon2), tenant isolation, RBAC, audit logs
│   │       ├── retail_catalog/            # Stores, ecommerce channels, canonical import & snapshots
│   │       ├── policies_campaigns/        # Versioned policies (margin/promo/stock) & campaigns
│   │       ├── gemini_intelligence/       # Gemini SDK client, schemas, prompts, deterministic fallback
│   │       ├── agent_runtime/             # AsyncIO autonomous shopper loop, barriers, budgets
│   │       ├── retail_twin/               # Ecommerce + POS services, TransactionEngine, Twin models
│   │       ├── safety_engine/             # Deterministic 17+ invariant auditor
│   │       ├── financial_risk/            # Deterministic financial exposure & finding lifecycle
│   │       ├── verdict/                   # Deterministic LAUNCH BLOCKED / READY / INCONCLUSIVE gate
│   │       └── reports/                   # Evidence report builder & PDF/CSV exporters
│   └── tests/                             # Unit, concurrency, API, WS, and Gemini-mocked E2E tests
│
├── database/
│   └── migrations/                        # Alembic migrations (SQLite-compatible)
│
└── frontend/
    ├── package.json
    ├── vite.config.ts
    └── src/
        ├── app/                           # Providers, ErrorBoundary, App root
        ├── api/                           # Typed REST + WebSocket client (no silent mock fallback)
        ├── components/                    # Reusable Tailwind UI primitives & Verdict badges
        ├── features/
        │   ├── auth/                      # Clean JWT auth (zero hardcoded credentials)
        │   ├── dashboard/                 # Executive overview & latest LAUNCH BLOCKED / READY status
        │   ├── campaign-studio/           # Channels, stores, policies, campaign setup & data import
        │   ├── twin-sandbox/              # Live Digital Twin inventory, prices, carts, orders
        │   ├── swarm-console/             # Live AsyncIO Gemini autonomous shopper WebSocket monitor
        │   ├── safety-findings/           # Violations, trace diffs, financial exposure, Gemini RCA
        │   └── verdict-reports/           # Launch gate scorecard & PDF/CSV export
        ├── layouts/
        ├── routes/
        └── types/
```

> **Migration Strategy for Existing Packages:** Existing top-level `simulation/`, `ai/`, and `integrations/` modules remain intact during transition. Each vertical slice will migrate/adapt tested domain logic cleanly into `backend/app/modules/` (or thin adapter imports) and remove obsolete files only after the replacement slice passes tests.

---

## 4. Dependency Plan

### 4.1 Python Backend (`pyproject.toml`)

**Add:**
- `google-genai>=1.0.0,<2.0.0` — Official Google Gemini API Python SDK (async `client.aio` support + structured JSON output).
- `aiosqlite>=0.20.0,<1.0.0` — Async SQLite driver for non-blocking `asyncio` persistence alongside SQLAlchemy 2.0 `create_async_engine`.
- *(FastAPI + Uvicorn `[standard]` already include `websockets` / Starlette `WebSocket` support; add `pytest-httpx` or use `unittest.mock` for Gemini API unit tests).*

**Keep:**
- `fastapi`, `uvicorn[standard]`, `pydantic`, `pydantic-settings`, `sqlalchemy>=2.0.36`, `alembic`, `structlog`, `argon2-cffi`, `PyJWT`, `email-validator`, `openpyxl`, `python-multipart`, `httpx`
- Dev: `pytest`, `pytest-asyncio`, `ruff`, `mypy`

**Remove / Make Optional:**
- `psycopg[binary]` — Remove as mandatory dependency (SQLite is the prototype DB).
- `redis` — Remove completely (replaced by in-process `asyncio.Queue` orchestration & event bus).

### 4.2 Frontend (`frontend/package.json`)

**Keep:**
- `react`, `react-dom`, `react-router-dom`, `@tanstack/react-query`, `tailwindcss`, `lucide-react`, `clsx`, `tailwind-merge`, `class-variance-authority`, `vitest`, `@testing-library/react`, `eslint`, `typescript`.

**Optional / Small Additions (only as UI slices need them):**
- Native browser `WebSocket` / `EventSource` needs **no** extra package.
- Recharts or lightweight SVG components for financial exposure & timeline charts (evaluate during Dashboard slice; prefer zero-bloat SVG/Tailwind components first).

---

## 5. Implementation Sequence (Vertical Slices)

Each phase delivers an independently testable vertical slice while keeping the repository runnable:

1. **Phase 1 — Foundation, Config, SQLite WAL & Security Hygiene**
   - Update `Settings` & `.env.example` for `GEMINI_API_KEY`, `GEMINI_MODEL`, and SQLite default (`sqlite+aiosqlite:///./data/bwe.db` / sync helper for Alembic).
   - Remove hardcoded `"LenskartDevPass2026!"` from `LoginPage.tsx`, remove silent error-swallowing mock fallback in `client.ts` & `AuthContext.tsx`, fix `RateLimitMiddleware` `X-Forwarded-For` trust boundary, and update `/health/ready` for SQLite + Gemini config readiness.
   - Set up local Python `.venv`, install dependencies (`google-genai`, `aiosqlite`), verify `pytest`, `ruff`, `mypy`.
2. **Phase 2 — Gemini Intelligence Layer (`gemini_intelligence`)**
   - Implement `GeminiProvider` via `google-genai` async client + `DeterministicGeminiFallback` (seeded offline mode).
   - Build structured Pydantic contracts for: (a) Campaign Brief -> Shopper Personas & Adversarial Goals, (b) Autonomous Shopper Step Decision (`observe -> choose allowlisted command + parameters + reasoning`), (c) Trace-grounded Root-Cause Explainer.
3. **Phase 3 — Retail Simulation Services & Digital Twin (`retail_twin`)**
   - Port/wrap `DigitalTwinManager` & `TransactionEngine` (`Decimal` math, ecommerce + POS store channels, `atomic` vs `vulnerable` mode toggle for realistic failure reproduction) to run cleanly with SQLite WAL + AsyncIO.
   - Add seeded demo retailer dataset loader on the backend (replacing `mockLenskartData.ts` client-side engine).
4. **Phase 4 — Autonomous Agent Runtime & Live WebSocket Bus (`agent_runtime`)**
   - Build AsyncIO simulation orchestrator with bounded concurrency, burst/race barriers (`asyncio.Barrier`), per-run Gemini token/step budgets, strict command allowlist/precondition gate, and checkpoint persistence.
   - Expose `WS /api/v1/simulations/{run_id}/ws` (and async SSE fallback) streaming live agent thoughts, ecommerce/POS tool calls, and stock mutations.
5. **Phase 5 — Deterministic Safety, Financial Risk & Verdict Engines**
   - Wire all 17+ deterministic invariants (`safety_engine`) + cross-channel ecommerce/POS checks into post-step & post-run evaluation.
   - Enhance `financial_risk` exposure calculator (margin bleed, oversell cost, promo/refund leakage) with explicit formulas & uncertainty.
   - Implement `verdict` engine emitting **`LAUNCH BLOCKED`**, **`READY`**, or **`INCONCLUSIVE`** with blocking evidence & 1-click retest.
6. **Phase 6 — React Dashboard Transformation**
   - Refactor `frontend/` routes and views into the cohesive 5-workspace experience: Overview, Campaign & Policy Studio, Autonomous Swarm Live Console (WebSocket), Failure & Financial Risk Inspector, and Launch Verdict & Exportable Report.
   - Update frontend Vitest suite to test real API contracts & WebSocket stream mocks (removing `mockRouter.ts` & `mockLenskartData.ts`).
7. **Phase 7 — End-to-End Verification, Concurrency Proof & Cleanup**
   - Verify end-to-end flows: (a) Oversell race between Ecommerce & POS store -> `LAUNCH BLOCKED`, (b) Coupon stacking / margin bleed -> `LAUNCH BLOCKED`, (c) Policy fixed + retest -> `READY`.
   - Remove obsolete Redis/Claude/mock-router files once superseded and verified; update `README.md`.

---

## 6. Key Risks & Technical Decisions

| Topic | Decision | Rationale & Mitigation |
|---|---|---|
| **SQLite Write Concurrency under AsyncIO** | Use SQLite **WAL mode** (`PRAGMA journal_mode=WAL`, `PRAGMA busy_timeout=5000`) + single-writer/serialized async lock or short `BEGIN IMMEDIATE` transactions in `TransactionEngine`. | SQLite allows concurrent reads during WAL writes, but concurrent write transactions serialize. For intentional oversell race demonstrations (`unprotected_demo` mode), read-then-check happens before serialized write; for safe mode, atomic `UPDATE ... WHERE` prevents oversells. |
| **Gemini Latency & Cost During Swarm Runs** | Run agents concurrently with bounded `asyncio.Semaphore`, cap `max_steps_per_agent` and `max_gemini_calls`, support hybrid mode (Gemini plans / dynamic decisions + deterministic fast-path fallback). | Prevents runaway API latency/quota usage while keeping autonomous multi-step shopper adaptability. Always keep `DeterministicFallbackProvider` for zero-cost CI tests. |
| **AI Safety & Non-Determinism** | Gemini **never** executes code, hits external URLs, writes financial ledger math, or decides `READY`/`LAUNCH BLOCKED`. | Every Gemini output is parsed into a strict Pydantic model, checked against the allowlisted command set and tenant policy preconditions before execution. Verdict & financial math remain 100% deterministic Python/`Decimal`. |
| **Real-Time Streaming Transport** | Primary **WebSocket** (`WS /api/v1/simulations/{run_id}/ws`) backed by an in-process `asyncio.Queue` Event Hub, plus optional SSE endpoint. | WebSocket gives bidirectional, low-overhead live streaming of autonomous agent steps and supports interactive pause/cancel signals; stays 100% inside the single FastAPI monolith. |
| **Verdict Naming Alignment** | Map internal/existing `BLOCKED` state to external/UI **`LAUNCH BLOCKED`** (keeping `READY` and `INCONCLUSIVE`). | Matches the new platform vision cleanly while preserving clear 3-state semantics (`READY`, `LAUNCH BLOCKED`, `INCONCLUSIVE` when data/coverage is insufficient). |
| **Removing Silent Mock Fallback Safely** | Keep existing `mockRouter.ts` untouched until Phase 3/6 backend seeding + new React views are ready; never silently mask HTTP `401`/`403`/`500` in production/dev API clients. | Preserves existing passing tests during early phases while eliminating the dangerous illusion that a broken/unauthenticated backend is succeeding. |
