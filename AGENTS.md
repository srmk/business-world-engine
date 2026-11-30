# Agent Instructions — Business World Engine

You are working on Business World Engine, an enterprise SaaS platform for omnichannel retail business simulation and pre-launch business-rule verification.

## Read first

Before making changes, read:
1. `README.md`
2. `docs/PRODUCT_REQUIREMENTS.md`
3. `docs/SYSTEM_ARCHITECTURE.md`
4. `docs/PROJECT_STRUCTURE.md`
5. The relevant module design documents

## Non-negotiable architecture rules

1. Keep frontend, backend, integration adapters, AI services and simulation runtime separated.
2. Enforce tenant isolation on the server and in database access. Never rely on frontend filtering for security.
3. Normalize external retail data into the canonical domain model.
4. Execute simulations only against an isolated Digital Twin or approved vendor sandbox. Never send simulated write operations to production retailer systems.
5. AI may generate structured personas, scenarios and explanations. AI must not generate executable code for the simulation runtime.
6. Validate every AI-generated object against strict schemas, allowed actions, preconditions and tenant policy before use.
7. Virtual actors may call only registered, allowlisted simulation commands.
8. Financial calculations, stock accounting, refund validation and invariant outcomes must be deterministic.
9. The Readiness Engine must not use an LLM to decide `READY`, `BLOCKED` or `INCONCLUSIVE`.
10. Every simulation must reference immutable versions of its campaign, business configuration, scenario definitions and Digital Twin snapshot.
11. Preserve evidence, audit history and reproducibility metadata.
12. Do not report estimated financial exposure as actual realized loss.
13. Do not claim global novelty. Use labels such as newly detected for this retailer, regression, previously known or unverified.
14. Never expose credentials in frontend bundles, logs, test fixtures, source control or API responses.

## Development workflow

For each task:
1. Inspect the existing repository and relevant documentation.
2. State assumptions and identify affected modules/files.
3. Present a concise implementation plan before large changes.
4. Implement one bounded feature or vertical slice at a time.
5. Add or update tests.
6. Run relevant tests, linting and type checks.
7. Inspect the diff for unrelated changes and security issues.
8. Report what changed, test results, known limitations and next steps.

Do not overwrite existing working modules without inspecting them first. Do not create placeholder screens that claim to perform real operations. If a feature is not implemented, label it clearly as unavailable or demo-only.

## Coding conventions

- Use typed interfaces and explicit schemas.
- Keep business logic out of HTTP route handlers and React presentation components.
- Use dependency injection for external services.
- Use UTC timestamps in storage; retain source timezone where relevant.
- Use decimal arithmetic for money; do not use binary floating-point for financial calculations.
- Use database transactions for inventory reservations, checkout, refunds and other state-changing simulation operations.
- Make long-running simulation jobs idempotent where possible.
- Use structured logs with correlation IDs and tenant context, while excluding secrets and sensitive payloads.
- Add migrations for schema changes.
- Prefer small, testable modules over oversized service files.

## Definition of done

A task is not complete merely because code was generated. It is complete only when:
- Acceptance criteria are met.
- Relevant automated tests pass.
- No known critical tenant-isolation or secret-handling issue is introduced.
- UI states include loading, empty, error and success where relevant.
- Documentation and API contracts are updated when behavior changes.
- The agent reports remaining gaps honestly.
