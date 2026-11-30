# Business World Engine

**AI-powered omnichannel retail business simulation and pre-launch business-rule verification platform.**

Business World Engine is a pre-launch flight simulator for modern omnichannel retail operations. Before a retailer launches a major sale, promotional campaign, pricing update, or checkout change, the engine simulates virtual shoppers and store staff inside an isolated Digital Twin—stress-testing how human behavior interacts with business rules and verifying deterministic invariants before real customers can trigger financial leaks.

---

## 1. Context: Modern Omnichannel Retail

Modern Omnichannel Retail is a unified business model where a retailer's physical and digital channels operate as one connected ecosystem. Rather than treating a website, mobile app, and physical store as separate businesses, omnichannel retail links them so a customer can move seamlessly between platforms during a single shopping journey.

While widely adopted today, omnichannel retail continues to evolve as AI, automation, and immersive technologies deepen the connection between online and offline shopping:

### Eyewear & Fashion
- **Lenskart**: Connects over 2,000 physical stores with its mobile app using a unified, real-time inventory system. Customers can try frames at home or in a store, scan a barcode to save details to their app profile, and order online. *(Included as the default pre-loaded demo workspace in this repository.)*
- **Shoppers Stop**: Uses an "Endless Aisle" setup across its department stores—if a size or color is out of stock on the rack, store staff order it from another branch's live inventory for home delivery or in-store pickup.
- **Aditya Birla Fashion and Retail (ABFRL)**: Brands such as Van Heusen, Allen Solly, and Pantaloons link store stock with online platforms so shoppers can check local store availability online, buy through the app, and return or exchange items at any nearby store.

### Electronics & Appliances
- **Croma**: Backed by the Tata Group, Croma lets customers check real-time product availability at their nearest store before visiting, with online orders often fulfilled directly from the closest local store rather than a distant central warehouse.
- **Reliance Digital**: Connects its physical store network with its e-commerce site and JioMart, enabling online ordering with express delivery straight from a neighborhood store.

### Beauty, Jewellery & Home
- **Nykaa**: Originally online-only, Nykaa now runs hundreds of physical outlets connected to its app, keeping loyalty points, personalized recommendations, and inventory availability synchronized across channels.
- **CaratLane**: Combines online browsing with physical experience stores—customers shortlist jewellery designs on the app, book a free try-at-home appointment, or visit a store where staff already see their online wishlist.
- **Wakefit**: Opened experience centers across major Indian cities where customers test mattresses in person while staff place orders directly into the central online fulfillment system.

---

## 2. The Problem Statement

**Core Problem:** Modern omnichannel retailers test whether their software crashes, not whether their business rules lose money. Because e-commerce websites, physical store POS registers, shared inventory pools, loyalty ledgers, and promotion engines are managed by separate teams, launching a new sale or system update routinely triggers silent business-logic failures. Every API returns `200 OK` without a single server error, yet overlapping rules leak millions in margin and force mass order cancellations before engineering notices.

Specifically, retailers suffer from four recurring, real-world failure modes:

### 1. Promo-Code Reuse, Stacking & Reward Logic Flaws
*(Engine Check: Mutual exclusivity, single-use atomicity, redemption limits, and cumulative discount caps)*
Missing mutual-exclusivity checks or race-condition protections allow shoppers to combine incompatible coupons, reuse single-use codes indefinitely, or stack loyalty points with sitewide sales—dropping checkout totals below manufacturing cost:
- **AWS Merch Store — Unlimited Free-Shipping Code Reuse**: [HackerOne Report #3426839](https://hackerone.com/reports/3426839) documents a server-side validation gap where a free-shipping promo code was not tracked per user or order, allowing indefinite reuse across any number of checkouts.
- **Instacart — Promo Redemption Race Condition**: [HackerOne Report #157996](https://hackerone.com/reports/157996) details a concurrency flaw in Instacart's coupon redemption endpoint that allowed a single promo code to be redeemed multiple times.
- **Curve — Cashback Tier Restriction Bypass**: [HackerOne Report #672487](https://hackerone.com/reports/672487) exposes a business-logic error allowing non-premium users to bypass merchant limits and claim cashback across all partner retailers.
- **Alternating Coupon-Stacking Logic Flaw (CWE-840)**: [Intigriti Coupon Stacking Write-Up](https://medium.com/@zabedullahpoyel/exploiting-coupon-stacking-to-get-a-free-checkout-intigriti-october-2026-ctf-write-up-07583809bee6) illustrates a classic CWE-840 checkout defect where the server checks each incoming code only against the last applied coupon rather than the full cart—enabling alternating codes (`NEWS30 → NIGHT20 → NEWS30 → NIGHT20`) to stack down to a `€0.00` checkout.

### 2. Unguarded Omnichannel Pricing & Feed Glitches
*(Engine Check: Minimum-margin floors, cost-basis checks, and cross-channel catalog sanity checks)*
Misconfigured catalog feeds or automated repricing rules push erroneous prices directly to online storefronts and physical store self-checkouts without minimum-margin guardrails:
- **Target — $14.99 Online & In-Store Self-Checkout Glitch**: [Benzinga — Target $14.99 Glitch Report](https://www.benzinga.com/news/21/10/23204630/target-glitch-lets-people-place-orders-for-14-99-including-500-gift-cards-heres-the-details) covers a system pricing error that dropped high-ticket items—including $500 gift cards, refrigerators, and appliances—to $14.99 simultaneously on Target.com and in physical stores.
- **Walmart.com — Sub-$1 Marketplace Catalog Glitch**: [Bring Me The News — Walmart.com Sub-$1 Price Glitch](https://bringmethenews.com/minnesota-lifestyle/walmart-com-price-glitch-drops-hundreds-of-items-below-1) reports on a catalog pricing error that listed hundreds of high-value products for under $1 on Walmart.com.
- **Amazon Sellers — 1p Automated Repricing Glitch**: [The Guardian — Amazon 1p RepricerExpress Glitch](https://www.theguardian.com/money/2014/dec/14/amazon-glitch-prices-penny-repricerexpress) documents how a repricing rule failure without a minimum-price floor dropped hundreds of third-party seller listings to £0.01 (1p), triggering thousands of rapid bulk orders and up to £100,000 in losses per merchant before orders could be halted.

### 3. Shared-Inventory Overselling & Fulfillment Failures
*(Engine Check: Concurrent omnichannel stock locks, open-order deductions, and store safety buffers)*
When online storefronts and physical store POS systems draw from a single stock pool without atomic locks or walk-in safety buffers, an online buyer and a walk-in shopper purchase the exact same last unit—resulting in phantom stock and mass cancellations:
- **Best Buy, Toys R Us, Fry's & Amazon — Black Friday Overselling Cancellations**: [CBS News — Retailers Cancel Black Friday Deals](https://www.cbsnews.com/sanfrancisco/news/consumerwatch-retailers-cancel-many-black-friday-deals/) documents how peak Black Friday order surges outpaced inventory synchronization at major retailers, causing systems to accept payments for out-of-stock products and cancel orders in droves.
- **Toys R Us — Holiday Operational & Fulfillment Breakdown**: [Retail Dive — Toys R Us Holiday Missteps Report](https://www.retaildive.com/news/toys-r-us-could-close-more-stores-or-liquidate/517440/) details peak-season online order and fulfillment failures acknowledged by Toys R Us leadership after paid holiday items failed to ship.
- **Best Buy Partner SLA — Open-Order Inventory Sync Requirement**: [Best Buy Supplier Direct Fulfillment SLAs](https://partners.bestbuy.com/-/supplier-direct-fulfillment-sdf-service-level-agreements) explicitly documents the technical root cause of retail overselling: passing raw `Quantity on hand` without subtracting unfulfilled open orders causes double-allocated inventory and mandatory cancellations.

### 4. Cross-Channel Return & Policy Loopholes
*(Engine Check: Cross-channel return verification, idempotent refunds, and reward/loyalty clawbacks)*
Siloed refund workflows allow customers to buy online to unlock bonus loyalty points, return the item at a physical store for a full refund, and retain the unearned points or abuse instant-refund policies:
- **NRF & Happy Returns — $890 Billion Annual Return Scale**: [NRF — 2024 Retail Returns to Total $890 Billion](https://nrf.com/media-center/press-releases/nrf-and-happy-returns-report-2024-retail-returns-total-890-billion) establishes the scale of omnichannel returns across online and physical retail channels.
- **Chain Store Age / NRF & Appriss Retail — Over $100 Billion in Return Fraud & Abuse**: [Chain Store Age — Return Fraud and Abuse Exceed $100 Billion](https://chainstoreage.com/losses-return-fraud-and-abuse-exceed-100-billion) breaks down over $100 billion in annual retail losses—including $21 billion in claims/appeasement abuse, fraudulent tender refunds, and bracketing—noting that only 35% of surveyed retailers use real-time behavioral verification to approve or block returns.
- **Inc. — $101 Billion in Fraudulent Reimbursement Attempts**: [Inc. — Hidden Among Year-End Shopping Returns](https://www.inc.com/bruce-crumley/hidden-among-year-end-shopping-returns-100-billion-in-fraud.html) highlights NRF findings on cross-channel return loopholes where physical stores refund merchandise obtained via fraudulent tender or disconnected transactions.

---

## 3. The Solution: Business World Engine

**Business World Engine** is an AI-powered pre-launch verification platform for omnichannel retail. It hydrates an isolated **Digital Twin** from normalized catalog, inventory, pricing, promotion, and policy snapshots, then deploys virtual buyer and store-staff actors to stress-test business rules before launch.

### 4-Step Operational Flow
1. **Campaign Rule-to-Persona Generator (GenAI + Deterministic Provider)**:
   Reads plain-English promotional and operational rules (e.g., *"Buy 1 Get 1 Gold Membership, excludes clearance, non-stackable, 48-hour BOPIS hold"*) and generates structured, schema-validated buyer and staff personas—such as *Coupon Stackers*, *Concurrent Flash Buyers*, and *Cross-Channel Returners*.
2. **Omnichannel Swarm Simulation (Allowlisted Tool-Calling Actors)**:
   Deploys virtual actors to execute multi-step journeys concurrently across online (`WEB_IN`, `APP_MOBILE`) and physical store (`POS_STORE`) channels against the isolated Digital Twin runtime—never touching production systems.
3. **Hybrid Invariant & Root-Cause Auditor (Deterministic Code + GenAI)**:
   - **Deterministic Invariant Engine**: Verifies hard mathematical invariants (`shared_stock >= 0`, `net_margin >= floor`, `refunded_total <= paid_total`, `promo_stacking == policy`).
   - **AI Root-Cause Explainer**: Translates multi-step transaction traces into clear bug explanations with exact reproduction steps and cited trace IDs—without ever overriding deterministic invariant outcomes.
4. **Pre-Launch Readiness Gate & 11-Section Evidence Report**:
   Deterministically computes `READY`, `BLOCKED`, or `INCONCLUSIVE` launch verdicts (with zero LLM involvement in the gate decision) and exports immutable PDF/CSV verification reports.

### Why It Beats Traditional Retail Testing

| Dimension | Traditional QA & Load Testing (Selenium, JMeter, k6) | Business World Engine |
|---|---|---|
| **What It Tests** | Server speed, button clicks, and scripted happy paths. | Cross-channel business rules, margin protection, and inventory integrity. |
| **How Edge Cases Are Found** | Engineers manually write tests for bugs they already thought of. | AI personas dynamically improvise multi-step exploits across channels. |
| **How Failures Are Detected** | HTTP `500` crashes, timeouts, or broken UI elements. | HTTP `200 OK` transactions that violate financial or stock invariants. |
| **Business Outcome** | Confirms the website stays online during traffic spikes. | Prevents margin bleed, double-sold inventory, and post-sale cancellations. |

---

## 4. System Architecture

The platform is built as a **modular monolith** with strict boundaries between presentation, API orchestration, domain logic, integration adapters, AI services, and the isolated simulation runtime:

```text
React Web Application (Vite + TypeScript + TanStack Query + Tailwind)
        |
        v
FastAPI Application (/api/v1)  [+ Client-Side Lenskart Demo Fallback when offline]
        |
        +--> Identity & Tenant Isolation (RBAC + Server-Side Tenant Scope)
        +--> Business / Channel / Location Management
        +--> Integration & Canonical Data Normalization (CSV/XLSX/JSON/Adapters)
        +--> Versioned Business Configurations & Campaigns (Immutable Hashes)
        +--> Persona & Scenario Studio (6-Gate Validator)
        +--> Simulation Orchestration & SSE Live Streaming
        +--> Findings, Readiness Gate & 11-Section BI Reporting
        |
        +----------------------+
        |                      |
        v                      v
AI Provider Gateway       Background Job Queue (Redis / Worker)
(Claude / Deterministic)       |
        |                      v
        +------------> Digital Twin Runtime (Isolated Sandbox)
                               |
                    +----------+----------+
                    |                     |
                    v                     v
              Transaction Engine    Event / Trace Store
                    |
                    v
             Deterministic Invariant Engine
                    |
                    v
             Findings & Financial Exposure Engine
                    |
                    v
             Deterministic Readiness Gate (READY | BLOCKED | INCONCLUSIVE)
```

### Non-Negotiable Architecture Rules
- **Simulation-Only Writes**: Simulations execute exclusively against an isolated Digital Twin or approved sandbox—never production retailer systems.
- **Deterministic Financials & Decisions**: Money arithmetic uses `Decimal` (`NUMERIC(19,4)`); inventory reservations, refunds, invariant checks, and `READY`/`BLOCKED`/`INCONCLUSIVE` readiness decisions are 100% deterministic (never delegated to an LLM).
- **AI Safety Boundaries**: AI may generate structured personas, scenarios, and root-cause explanations, but cannot generate executable runtime code. Every AI output passes strict schema, allowlist, precondition, and tenant-policy validation gates.
- **Immutable Reproducibility**: Every simulation run pins immutable versions of its Digital Twin snapshot, business configuration, campaign version, scenario definitions, and RNG seed.

---

## 5. Tech Stack

| Layer | Technologies |
|---|---|
| **Frontend** | React 18, TypeScript 5.7, Vite 5, React Router v7, TanStack React Query v5, Tailwind CSS, Lucide Icons, Vitest + React Testing Library |
| **Backend API** | Python 3.12+, FastAPI, Pydantic v2, Pydantic Settings, Uvicorn, Structlog |
| **Database & Migrations** | PostgreSQL 16 (production/Docker), SQLite (test/local fallback), SQLAlchemy 2.0, Alembic |
| **Queue & Cache** | Redis 7 (background simulation/import jobs & rate limiting) |
| **Security & Auth** | Argon2 (`argon2-cffi`), PyJWT (`HS256`), server-enforced RBAC & tenant isolation |
| **AI & Simulation** | Provider-abstracted AI Gateway (Anthropic Claude + offline deterministic fixture provider), Python Digital Twin transaction & invariant engine |
| **Tooling & Infrastructure** | Docker Compose, MinIO (local S3-compatible artifact storage), Pytest, Ruff, Mypy (`strict = true`) |

---

## 6. How to Run

### Option A: Instant Frontend Playable Demo (Pre-Loaded Lenskart Workspace)
You can explore all 11 dashboards and run interactive omnichannel simulations immediately—no Docker, PostgreSQL, or Redis required, and signup is detached so you start directly inside the **Lenskart Solutions** workspace:

```bash
cd frontend
npm install
npm run dev
```
*(On Windows PowerShell, if `npm.ps1` is blocked by execution policy, use `npm.cmd` or `cmd /c "npm run dev"`.)*

Open **`http://localhost:5173`** in your browser:
- You are automatically signed in as **Priya Sharma (Retail Operations Lead)** under **Lenskart Solutions**.
- All dashboards (**System Status**, **Onboarding**, **Business & Stores**, **Team & Roles**, **Integrations & Snapshots**, **Business Policies**, **Customer Studio**, **Scenario Engine**, **Simulations**, **Findings & Readiness**, and **Reports & BI**) are populated with Lenskart omnichannel eyewear data.
- Go to **Simulations** to create, start, pause, resume, and inspect live simulation runs.

### Option B: Full Stack with Docker Compose (PostgreSQL + Redis + MinIO + FastAPI + Vite)
1. Copy the example environment file:
   ```bash
   cp .env.example .env
   ```
2. Start all services (automatically runs `alembic upgrade head` on backend startup):
   ```bash
   docker compose up --build
   ```
3. Access the services:
   - **Frontend**: `http://localhost:5173`
   - **Backend API v1**: `http://localhost:8000/api/v1`
   - **OpenAPI Docs**: `http://localhost:8000/api/v1/docs`
   - **MinIO Console**: `http://localhost:9001`

### Option C: Local Backend + Frontend (Without Docker)
1. **Backend**:
   ```bash
   python -m venv .venv
   # Linux/macOS: source .venv/bin/activate
   # Windows PowerShell: .venv\Scripts\Activate.ps1
   pip install -e ".[dev]"
   alembic upgrade head
   uvicorn backend.app.main:app --reload --host 0.0.0.0 --port 8000
   ```
2. **Frontend** (in a second terminal):
   ```bash
   cd frontend
   npm install
   npm run dev
   ```

### Running Tests, Type Checks & Linting
- **Frontend**:
  ```bash
  cd frontend
  npm run typecheck
  npm test
  npm run lint
  npm run build
  ```
- **Backend, Simulation, AI & Integrations**:
  ```bash
  pytest
  ruff check .
  mypy .
  ```

---

## 7. Documentation Map

| File | Purpose |
|---|---|
| [AGENTS.md](AGENTS.md) | Engineering rules, security invariants, and workflow conventions |
| [docs/PRODUCT_REQUIREMENTS.md](docs/PRODUCT_REQUIREMENTS.md) | Product scope, users, journeys, and acceptance criteria |
| [docs/SYSTEM_ARCHITECTURE.md](docs/SYSTEM_ARCHITECTURE.md) | Architecture, components, and runtime flow |
| [docs/PROJECT_STRUCTURE.md](docs/PROJECT_STRUCTURE.md) | Monorepo layout and module boundaries |
| [docs/DOMAIN_MODEL.md](docs/DOMAIN_MODEL.md) | Canonical retail domain model and terminology |
| [docs/DATABASE_DESIGN.md](docs/DATABASE_DESIGN.md) | Relational entities, RLS, and money precision |
| [docs/API_CONTRACTS.md](docs/API_CONTRACTS.md) | API boundaries and endpoint conventions |
| [docs/INTEGRATION_DESIGN.md](docs/INTEGRATION_DESIGN.md) | Connectors, imports, mapping, and data quality |
| [docs/DIGITAL_TWIN_DESIGN.md](docs/DIGITAL_TWIN_DESIGN.md) | Isolated simulation environment and transaction model |
| [docs/AI_DESIGN.md](docs/AI_DESIGN.md) | Persona generation, scenario generation, and AI boundaries |
| [docs/INVARIANT_CATALOG.md](docs/INVARIANT_CATALOG.md) | Deterministic business rules verified by the auditor |
| [docs/READINESS_AND_FINDINGS.md](docs/READINESS_AND_FINDINGS.md) | Findings, evidence, financial exposure, and launch decisions |
| [docs/SECURITY_DESIGN.md](docs/SECURITY_DESIGN.md) | Tenant isolation, secrets, and safe execution |
| [docs/IMPLEMENTATION_ROADMAP.md](docs/IMPLEMENTATION_ROADMAP.md) | Phased build plan and completion gates |
| [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md) | Local setup, Docker, and database migration guide |

---

## 8. References & Evidence

### Omnichannel Retail Industry Context
1. Statista — Omnichannel Retail in India: https://www.statista.com/topics/11762/omnichannel-retail-in-india/?srsltid=AY6E9611mrdLtjcnmsqR7E-3gDkhG-6aPQti4fq2ZAbwBdB-REIRT8lt
2. LinkedIn — India Omnichannel Retail Growth Overview: https://www.linkedin.com/posts/puneetkumarm_retail-omnichannel-indiagrowth-activity-7302950980759818240-rhiD
3. Pragma — Omnichannel E-Commerce Case Studies: https://www.bepragma.ai/blogs/omnichannel-e-commerce
4. YouTube — Omnichannel Retail Architecture & Flows: https://www.youtube.com/watch?v=JmTwBSY9_vs&t=9

### Promo-Code Reuse, Stacking & Reward Logic Flaws
5. AWS Merch Store — Unlimited Free-Shipping Code Reuse: [HackerOne Report #3426839](https://hackerone.com/reports/3426839)
6. Instacart — Promo Redemption Race Condition: [HackerOne Report #157996](https://hackerone.com/reports/157996)
7. Curve — Cashback Tier Restriction Bypass: [HackerOne Report #672487](https://hackerone.com/reports/672487)
8. Alternating Coupon-Stacking Logic Flaw (CWE-840): [Intigriti Coupon Stacking Write-Up](https://medium.com/@zabedullahpoyel/exploiting-coupon-stacking-to-get-a-free-checkout-intigriti-october-2026-ctf-write-up-07583809bee6)

### Unguarded Omnichannel Pricing & Feed Glitches
9. Target — $14.99 Online & In-Store Self-Checkout Glitch: [Benzinga — Target $14.99 Glitch Report](https://www.benzinga.com/news/21/10/23204630/target-glitch-lets-people-place-orders-for-14-99-including-500-gift-cards-heres-the-details)
10. Walmart.com — Sub-$1 Marketplace Catalog Glitch: [Bring Me The News — Walmart.com Sub-$1 Price Glitch](https://bringmethenews.com/minnesota-lifestyle/walmart-com-price-glitch-drops-hundreds-of-items-below-1)
11. Amazon Sellers — 1p Automated Repricing Glitch: [The Guardian — Amazon 1p RepricerExpress Glitch](https://www.theguardian.com/money/2014/dec/14/amazon-glitch-prices-penny-repricerexpress)

### Shared-Inventory Overselling & Fulfillment Failures
12. Best Buy, Toys R Us, Fry's & Amazon — Black Friday Overselling Cancellations: [CBS News — Retailers Cancel Black Friday Deals](https://www.cbsnews.com/sanfrancisco/news/consumerwatch-retailers-cancel-many-black-friday-deals/)
13. Toys R Us — Holiday Operational & Fulfillment Breakdown: [Retail Dive — Toys R Us Holiday Missteps Report](https://www.retaildive.com/news/toys-r-us-could-close-more-stores-or-liquidate/517440/)
14. Best Buy Partner SLA — Open-Order Inventory Sync Requirement: [Best Buy Supplier Direct Fulfillment SLAs](https://partners.bestbuy.com/-/supplier-direct-fulfillment-sdf-service-level-agreements)

### Cross-Channel Return & Policy Loopholes
15. NRF & Happy Returns — $890 Billion Annual Return Scale: [NRF — 2024 Retail Returns to Total $890 Billion](https://nrf.com/media-center/press-releases/nrf-and-happy-returns-report-2024-retail-returns-total-890-billion)
16. Chain Store Age / NRF & Appriss Retail — Over $100 Billion in Return Fraud & Abuse: [Chain Store Age — Return Fraud and Abuse Exceed $100 Billion](https://chainstoreage.com/losses-return-fraud-and-abuse-exceed-100-billion)
17. Inc. — $101 Billion in Fraudulent Reimbursement Attempts: [Inc. — Hidden Among Year-End Shopping Returns](https://www.inc.com/bruce-crumley/hidden-among-year-end-shopping-returns-100-billion-in-fraud.html)
