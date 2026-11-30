# Security and Safety Design

## 1. Tenant isolation

- Derive tenant context from authenticated membership.
- Enforce tenant ownership in service and repository layers.
- Consider PostgreSQL row-level security as defense in depth.
- Test cross-tenant access attempts.
- Scope object storage paths and background jobs by tenant.
- Never trust a tenant ID supplied only by the browser.

## 2. Authentication and authorization

- Use secure password hashing or a trusted identity provider.
- Apply role-based permissions and least privilege.
- Protect administrative and integration operations.
- Rotate credentials and revoke sessions appropriately.
- Audit security-sensitive actions.

## 3. Secrets

- Use a secret manager or encrypted credential service.
- Store secret references in application records.
- Never return secret values to the frontend.
- Redact secrets from logs, traces, exceptions and test output.
- Keep `.env` files out of source control.

## 4. Integration security

- Prefer read-only production access.
- Restrict outbound destinations to approved hosts.
- Defend against SSRF, unsafe redirects and DNS rebinding where applicable.
- Apply connection timeouts, response size limits and rate limits.
- Validate webhook signatures.
- Validate and scan uploaded files.
- Never execute imported file content as code.

## 5. Simulation safety

- Simulations run only in isolated Digital Twin instances or approved vendor sandboxes.
- No arbitrary URL or shell execution from AI-generated scenarios.
- Use an allowlisted command registry.
- Apply per-run limits for actors, commands, concurrency, time and resource consumption.
- Keep synthetic customer data separate from real customer data.
- Require explicit authorization before using retailer data for simulation.

## 6. Data protection

- Minimize imported personal data; prefer anonymized or synthetic data.
- Define retention and deletion policies.
- Encrypt data in transit and at rest using infrastructure controls.
- Restrict access to raw source files and evidence artifacts.
- Avoid sending unnecessary retailer or customer data to AI providers.

## 7. Auditability

Record who created integrations, changed business rules, published configuration versions, started or cancelled simulations, exported reports and changed access permissions.
