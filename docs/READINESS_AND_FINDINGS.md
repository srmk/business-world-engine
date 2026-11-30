# Findings, Evidence and Launch Readiness

## 1. Finding lifecycle

A finding is created from a deterministic invariant failure or another explicitly defined verification rule. AI explanation is attached as supporting analysis, not as the source of truth.

## 2. Finding categories

- `NEW_FOR_TENANT`: not previously recorded for this retailer.
- `KNOWN`: previously detected and still present.
- `REGRESSION`: a previously resolved finding has reappeared.
- `RELATED`: similar root cause or invariant family.
- `UNVERIFIED`: evidence is insufficient to confirm or dismiss.

Do not describe a finding as globally novel unless a separate, defensible global novelty process exists.

## 3. Severity

Suggested levels:
- Critical
- High
- Medium
- Low
- Informational

Severity should be determined by deterministic policy using business impact, scope, reproducibility and confidence. AI may recommend a severity for review but cannot silently override policy.

## 4. Evidence

Preserve:
- Simulation run and scenario
- Actor and journey
- Command/event trace
- Relevant before/after state
- Invariant and policy version
- Product, order, store and channel references
- Timestamp
- Reproduction instructions
- Snapshot and configuration references

## 5. Financial exposure

Exposure is an estimate, not realized loss. Each estimate must show:
- Formula
- Inputs and assumptions
- Number of affected transactions
- Unit price or margin basis
- Confidence or uncertainty
- Time horizon, if extrapolated

Do not extrapolate a single synthetic failure into a claimed real-world loss without explicit assumptions.

## 6. Readiness states

### READY
Mandatory integrations and data are valid, required scenario and channel coverage thresholds are met, no blocking violation exists, and no mandatory check remains unverified.

### BLOCKED
At least one confirmed finding violates a blocking policy.

### INCONCLUSIVE
Required data, integration, evidence or test coverage is missing or invalid, preventing a reliable decision.

## 7. Decision policy

Readiness is computed from:
- Critical and high-severity findings
- Mandatory invariant outcomes
- Required scenario coverage
- Channel and integration coverage
- Data quality and freshness
- Explicit retailer launch policies

The decision must be deterministic and auditable. Store the policy version and all inputs used.

## 8. Retesting

A retest creates a new simulation run. Never rewrite the old run. Link the new result to the original finding family and compare outcomes.
