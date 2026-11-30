# System Architecture

## 1. Architectural style

Use a modular monolith for the initial product, with independently testable modules and background workers. Do not prematurely split the application into microservices. Keep clear boundaries so high-load components can be extracted later.

## 2. Logical architecture

```text
React Web Application
        |
        v
FastAPI Application / API v1
        |
        +--> Identity and Tenant Management
        +--> Business / Channel / Location Management
        +--> Integration and Canonical Data
        +--> Configuration and Campaign Management
        +--> Persona and Scenario Management
        +--> Simulation Orchestration
        +--> Findings / Readiness / Reporting
        |
        +----------------------+
        |                      |
        v                      v
AI Provider Gateway       Background Job Queue
        |                      |
        v                      v
Persona / Scenario        Simulation Workers
Generation                and Import Workers
                               |
                               v
                       Digital Twin Runtime
                               |
                    +----------+----------+
                    |                     |
                    v                     v
              Transaction Engine    Event / Evidence Store
                    |
                    v
             Invariant Engine
                    |
                    v
             Findings Engine
                    |
                    v
             Readiness Engine
```

## 3. Main layers

### Presentation
React application, typed API client, route guards, reusable components, feature modules and live monitoring.

### Application/API
FastAPI routes, authentication, authorization, request validation, use cases and response serialization. Keep domain logic out of route handlers.

### Domain
Business policies, canonical entities, campaign versioning, scenario validation, transaction rules, invariants and readiness policies.

### Infrastructure
PostgreSQL repositories, Redis queue, object storage, secret provider, external API clients, event streaming and observability.

### AI
Provider abstraction, prompt templates, structured output parsing, persona generation, scenario generation and root-cause explanation.

### Simulation
Digital Twin state, virtual actors, allowed commands, event scheduler, transaction engine, deterministic invariants and evidence capture.

## 4. Runtime data flow

1. Integration adapter reads authorized source data or receives an uploaded file.
2. Adapter maps source records into canonical entities.
3. Data quality engine validates completeness and consistency.
4. Snapshot service creates an immutable, timestamped simulation snapshot.
5. User selects campaign and configuration versions.
6. AI generator proposes structured scenarios.
7. Schema and policy validators approve scenarios.
8. Orchestrator schedules virtual actors and commands.
9. Digital Twin transaction engine applies commands to isolated state.
10. Invariant engine evaluates state and event history.
11. Finding service stores violations and evidence.
12. AI may explain the verified evidence.
13. Readiness engine evaluates deterministic gates and coverage.
14. Reporting service creates a reproducible report.

## 5. Key boundaries

- AI never calls retailer endpoints directly.
- Virtual actors never call arbitrary URLs.
- Integration adapters never execute simulated write operations against production.
- Readiness service consumes verified findings and coverage, not free-form AI conclusions.
- Frontend does not calculate authoritative financial or inventory outcomes.
- Each simulation is pinned to immutable inputs.

## 6. Initial deployment topology

For MVP, deploy:
- One frontend application.
- One FastAPI application.
- One or more background worker processes.
- PostgreSQL.
- Redis.
- Object storage.
- Optional AI provider API.

Keep modules in one repository and one deployable backend initially. Scale workers separately from API processes.

## 7. Reliability patterns

- Use database transactions for inventory and financial state changes.
- Use idempotency keys for commands that may be retried.
- Use an outbox or equivalent reliable event publication pattern when database changes must produce events.
- Persist simulation state and checkpoints.
- Make job retries bounded and observable.
- Use correlation IDs across API, worker, simulation and evidence records.
- Record random seed and scheduler configuration for reproducibility.
