# Recommended Project Structure

Use a monorepo. Create directories as their modules are implemented; do not create hundreds of empty placeholder files.

```text
business-world-engine/
├── AGENTS.md
├── README.md
├── .env.example
├── .gitignore
├── docker-compose.yml
├── pyproject.toml
├── package.json
│
├── docs/
│   ├── PRODUCT_REQUIREMENTS.md
│   ├── SYSTEM_ARCHITECTURE.md
│   ├── PROJECT_STRUCTURE.md
│   ├── DOMAIN_MODEL.md
│   ├── DATABASE_DESIGN.md
│   ├── API_CONTRACTS.md
│   ├── INTEGRATION_DESIGN.md
│   ├── DIGITAL_TWIN_DESIGN.md
│   ├── AI_DESIGN.md
│   ├── INVARIANT_CATALOG.md
│   ├── READINESS_AND_FINDINGS.md
│   ├── SECURITY_DESIGN.md
│   └── IMPLEMENTATION_ROADMAP.md
│
├── frontend/
│   ├── package.json
│   ├── vite.config.ts
│   ├── src/
│   │   ├── app/
│   │   ├── routes/
│   │   ├── layouts/
│   │   ├── components/
│   │   ├── features/
│   │   │   ├── auth/
│   │   │   ├── onboarding/
│   │   │   ├── business-profile/
│   │   │   ├── integrations/
│   │   │   ├── business-configuration/
│   │   │   ├── customer-studio/
│   │   │   ├── campaigns/
│   │   │   ├── simulations/
│   │   │   ├── monitoring/
│   │   │   ├── findings/
│   │   │   └── reports/
│   │   ├── api/
│   │   ├── hooks/
│   │   ├── lib/
│   │   └── types/
│   └── tests/
│
├── backend/
│   ├── app/
│   │   ├── main.py
│   │   ├── core/
│   │   ├── api/v1/
│   │   ├── modules/
│   │   │   ├── identity/
│   │   │   ├── tenants/
│   │   │   ├── businesses/
│   │   │   ├── locations/
│   │   │   ├── channels/
│   │   │   ├── integrations/
│   │   │   ├── canonical_data/
│   │   │   ├── configurations/
│   │   │   ├── campaigns/
│   │   │   ├── personas/
│   │   │   ├── scenarios/
│   │   │   ├── simulations/
│   │   │   ├── findings/
│   │   │   ├── readiness/
│   │   │   └── reports/
│   │   ├── infrastructure/
│   │   └── workers/
│   └── tests/
│
├── simulation/
│   ├── digital_twin/
│   ├── actors/
│   ├── scheduler/
│   ├── commands/
│   ├── transactions/
│   ├── events/
│   ├── invariants/
│   ├── evidence/
│   └── tests/
│
├── ai/
│   ├── providers/
│   ├── prompts/
│   ├── schemas/
│   ├── persona_generator/
│   ├── scenario_generator/
│   └── root_cause/
│
├── integrations/
│   ├── base/
│   ├── file_import/
│   ├── rest/
│   ├── ecommerce/
│   ├── pos/
│   └── erp/
│
├── database/
│   ├── migrations/
│   └── seeds/
│
├── infrastructure/
│   ├── docker/
│   └── scripts/
│
└── tests/
    ├── integration/
    ├── end_to_end/
    └── fixtures/
```

## Module conventions

Each backend module should generally contain:
- `domain/`: entities, value objects, policies and domain errors.
- `schemas/`: Pydantic request/response contracts.
- `services/`: application use cases.
- `repositories/`: persistence interfaces and implementations.
- `routes.py`: HTTP endpoints only.
- `tests/`: module tests.

Avoid forcing this exact internal layout on very small modules. Keep boundaries meaningful rather than ceremonial.
