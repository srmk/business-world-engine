# API Contracts — Initial Plan

All APIs are versioned under `/api/v1`. Use JSON, consistent error envelopes, request validation and pagination for collection endpoints.

## 1. Conventions

- Authenticate every non-public endpoint.
- Resolve tenant context from the authenticated membership, not a client-supplied tenant ID alone.
- Use UUID identifiers.
- Use ISO 8601 timestamps.
- Use decimal strings or a documented decimal JSON representation for money.
- Return structured validation errors.
- Support idempotency keys for commands that may be retried.
- Include correlation IDs in responses and logs.

## 2. Suggested endpoint groups

### Identity
- `POST /auth/register`
- `POST /auth/login`
- `POST /auth/logout`
- `GET /auth/me`

### Retailer onboarding
- `GET /onboarding` returns the authenticated account's saved configuration and integration setup states.
- `PUT /onboarding/draft` persists partial onboarding progress for the authenticated account.
- `POST /onboarding/complete` validates the full configuration, creates its retailer and selected channel records, and marks the account onboarded.
- Onboarding requests are scoped to the verified account from the bearer token; client-supplied tenant identifiers are not accepted.
- Integration setup states distinguish demo simulations from real connections. Onboarding does not claim an external integration is connected.
- UrbanStyle demo accounts bypass onboarding and use the pre-seeded retailer data.

### Business and locations
- `GET /business-profile`
- `PUT /business-profile`
- `GET /locations`
- `POST /locations`
- `PATCH /locations/{location_id}`
- `GET /channels`
- `POST /channels`

### Products and inventory

- `GET /catalog/products` returns authenticated-retailer products with backend search, category/stock/status filters, sorting, pagination, summary metrics and currency.
- `POST /catalog/products` creates a product and its shared inventory position in one transaction.
- `PATCH /catalog/products/{product_id}` updates product prices and shared stock; the stock adjustment is recorded in inventory movement history.
- `DELETE /catalog/products/{product_id}` archives the product without deleting order/simulation evidence.
- `POST /catalog/products/{product_id}/restore` reactivates an archived product.
- `POST /catalog/products/import` accepts UTF-8 CSV using the exported catalog columns. Rows are validated before an all-or-nothing transaction.
- `GET /catalog/products/export` downloads the authenticated retailer's CSV.
- `GET /catalog/products/{product_id}/activity` returns persisted inventory movements and order sales. The current schema has no reservation event history; it reports the live reserved quantity and marks reservation history unavailable.
- Existing `/products`, `/products/{id}`, `/inventory` and `/inventory/{product_id}` reads require an authenticated account and resolve retailer scope from that account.
- Inventory management currently writes the shared omnichannel pool supported by the simulation runtime; separate/warehouse inventory writes remain unavailable.

### Integrations
- `GET /integrations`
- `POST /integrations`
- `POST /integrations/{id}/test`
- `POST /integrations/{id}/imports`
- `GET /integrations/{id}/sync-runs`
- `GET /integrations/{id}/data-quality`

### Business configuration
- `GET /business-configurations`
- `POST /business-configurations`
- `POST /business-configurations/{id}/versions`
- `POST /business-configurations/{id}/publish`

### Personas and scenarios
- `GET /personas`, `GET /shoppers`, and `POST /personas/generate` require a bearer token and scope all records to the authenticated retailer.
- `GET /population-configuration` returns the retailer's saved shopper counts, persona assignments, channel split, and supported simulation settings; absent a saved configuration, it returns the UrbanStyle-compatible 20-shopper defaults.
- `PUT /population-configuration` validates that exactly four supported personas are configured, persona counts and the ecommerce/physical-store split each equal the 1–20 shopper total, then persists assignments and settings. Saving requires the backend-generated persona cohort.
- `POST /personas/generate` persists the default 20-shopper configuration and its channel assignments when the retailer has not saved one yet; existing saved settings are reapplied to the generated cohort.
- For the retailer currently resolved by the simulation API (UrbanStyle demo), simulation creation uses the saved population configuration for active shopper count, channel assignments, concurrency, action budget, reproducibility seed, and sandbox reset setting; disabled synthetic shoppers are excluded. Other retailers remain unavailable to simulation launch until that API is retailer-scoped.
- `GET /scenarios`
- `POST /scenarios/generate`
- `POST /scenarios/{id}/validate`

### Campaigns and simulation
- Campaign endpoints require a bearer token and resolve the retailer from the authenticated account.
- `POST /campaigns/understand` calls the server-side Gemini integration and returns strict structured campaign rules or clarification questions. AI output is a proposal only.
- `POST /campaigns/validate` runs deterministic configuration checks against the authenticated retailer's current products and channels. It returns preliminary risks and always reports `safety_verdict: not_evaluated`; only a simulation and deterministic readiness engine can issue a launch verdict.
- `GET /campaigns`, `POST /campaigns`, `GET /campaigns/{id}`, `PATCH /campaigns/{id}`, and `PATCH /campaigns/{id}/status` list and persist tenant-scoped campaign drafts and structured rules.
- Campaign offers and coupon records are synchronized to the simulation catalog. Simulation orders resolve policy limits against the selected simulation campaign ID rather than unrelated active campaigns.
- The UrbanStyle demo's selected-campaign path launches in `VULNERABLE` mode against the isolated Digital Twin to reproduce configured defects; it does not write to production retailer systems.
- `POST /simulations/review/validate` checks that the authenticated UrbanStyle demo account has a saved campaign, active products with shared inventory, and a persisted shopper cohort matching its saved persona/channel distribution. This structural validation does not evaluate or pass safety checks.
- `POST /simulations/review/launch` repeats that backend validation before creating and starting the run. It is restricted to the authenticated UrbanStyle demo account; other retailers remain unavailable until execution uses retailer-owned isolated snapshots. The four deterministic safety outcomes remain pending until simulation execution completes.
- Every simulation API requires an authenticated retailer. List operations return only that retailer's runs, and simulation-ID routes return not-found unless the run belongs to the authenticated retailer. Create/start/review-launch remain demo-only until execution uses a per-run isolated Digital Twin rather than the retailer's mutable catalog.
- `GET /simulations/{id}/status` includes simulation and campaign names/IDs and backend-reported shopper lifecycle counts.
- `GET /simulations/{id}/stream` streams replayable SSE events. Each event includes a stable public event record ID for client-side deduplication; event records exclude private agent reasoning.
- The runtime currently supports cooperative cancellation, but not pause/resume. Clients must not imply that pausing or resuming is available.
- `GET /campaigns`
- `POST /campaigns`
- `POST /campaigns/{id}/versions`
- `POST /simulations`
- `GET /simulations/{id}`
- `POST /simulations/{id}/start`
- `POST /simulations/{id}/cancel`
- `GET /simulations/{id}/events`
- `GET /simulations/{id}/stream`

### Findings and reports
- `GET /simulations/{id}/findings`
- `GET /findings/{id}`
- `POST /findings/{id}/retests`
- `GET /simulations/{id}/readiness`
- `GET /reports/{id}`
- `POST /reports/{id}/exports`
- UrbanStyle remediation uses `GET /simulations/{id}/fixes`, `POST /simulations/{id}/findings/{finding_id}/decision`, and `POST /simulations/{id}/retest`. These routes require the authenticated demo retailer and verify simulation ownership.
- Fix decisions accept only `approve` or `reject`; the backend maps supported failed checks to allowlisted deterministic safeguards. An approved remediation is enforced by the existing `FIXED` simulation runtime, not by an AI-generated patch.
- A retest creates a new run, retains the source finding history and shopper assignments, reuses the source campaign, seed, risk assumptions, and resets the isolated inventory state before execution. Retest outcome is persisted as `verified_fixed`, `verification_failed`, or `unverified`; a client must rely on the returned deterministic checks and verdict.
- The Findings workspace exports the persisted report payload as JSON and verified finding rows as CSV in the browser. These downloads are assembled from API data and do not imply a separately persisted server export job.

## 3. Simulation lifecycle

Suggested states:
`DRAFT -> VALIDATING -> QUEUED -> RUNNING -> COMPLETED`

Terminal or exceptional states:
`FAILED`, `CANCELLED`, `INCONCLUSIVE`.

Do not mark a run completed until all required execution and verification steps have finished.

## 4. API documentation

Use OpenAPI generated by FastAPI. Treat API schemas as contracts. Update frontend types and tests when contracts change.
