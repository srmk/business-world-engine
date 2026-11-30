# AI Design and Guardrails

## 1. AI responsibilities

AI may:
- Interpret retailer business-rule descriptions.
- Generate structured customer personas.
- Propose adversarial scenarios.
- Suggest scenario variations.
- Summarize event traces.
- Explain already verified findings.
- Suggest remediation options for human review.

AI must not:
- Execute arbitrary generated code.
- Call arbitrary retailer URLs.
- Directly mutate production systems.
- Authoritatively calculate balances, margins or stock.
- Decide whether a deterministic invariant passed.
- Make the final launch-readiness decision.

## 2. Provider abstraction

Define an internal provider interface so model vendors can be changed without rewriting domain logic. Keep prompts, schemas, provider clients and business services separate.

## 3. Structured output

Require JSON or equivalent structured output. Validate:
- Schema and version
- Allowed persona traits
- Allowed scenario categories
- Allowed commands
- Preconditions
- Assertion identifiers
- Execution limits
- Tenant policy constraints

Reject invalid or unsafe output. Do not attempt to repair an invalid scenario by executing it.

## 4. Persona design

Behavioral traits may include:
- Purchase frequency
- Price sensitivity
- Coupon usage
- Impulse buying
- Loyalty usage
- Return tendency
- Channel preference
- Shopping time preference

Demographics are optional and should not be used to infer sensitive characteristics or make unfair decisions.

## 5. Scenario generation

Combine:
- Curated scenario templates
- Business-rule-derived scenarios
- AI-proposed edge cases
- Property-based and fuzz testing
- Historical regression scenarios

AI discovery is not proof of exhaustive coverage.

## 6. Root-cause explanation

Provide the model with verified evidence, relevant business policy and a bounded trace. Ask it to explain likely cause and suggest remediation. Label explanations as AI-assisted and preserve the deterministic finding separately.

## 7. Cost and scale

Do not create one LLM agent per virtual customer. Generate personas and scenario plans in batches, then execute lightweight actors in application code. Use model calls only when reasoning adds value.
