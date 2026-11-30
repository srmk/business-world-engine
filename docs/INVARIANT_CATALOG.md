# Deterministic Invariant Catalog

## 1. Purpose

An invariant is an executable business correctness rule evaluated against Digital Twin state and event history. Invariant outcomes must be deterministic and testable.

## 2. Pricing and margin

Examples:
- Final selling price must satisfy the configured minimum price policy.
- Discount must not exceed configured limits.
- Net margin must satisfy the configured margin floor where reliable cost data exists.
- Channel price differences must comply with the retailer's channel policy.
- Invalid or extreme price changes must be flagged before they can affect a simulated checkout.

Do not calculate margin when cost data is missing or unreliable. Report the check as unverified.

## 3. Promotion and coupon

Examples:
- Mutually incompatible promotions must not stack.
- Single-use coupon redemption must be atomic and limited according to policy.
- Coupon eligibility and validity windows must be respected.
- Loyalty redemption and discounts must follow configured compatibility rules.
- Final price must not violate the configured floor.

## 4. Inventory

Examples:
- Available-to-sell quantity must not become negative.
- A single unit cannot be committed to two successful orders.
- Reservations must expire or release according to policy.
- Store buffers and channel allocations must be respected.
- Duplicate commands must not create duplicate stock movements.

## 5. Returns, refunds and loyalty

Examples:
- Refund amount cannot exceed the eligible refundable amount.
- Duplicate refund requests must be idempotent or rejected.
- Returned quantities cannot exceed eligible purchased quantities.
- Loyalty points must be reversed according to the configured full or partial return policy.
- Cash refund and points reversal must remain consistent with retailer policy.

## 6. Transaction integrity

Examples:
- Order transitions must follow allowed state transitions.
- A failed checkout must not leave an unintended committed reservation.
- Repeated requests with the same idempotency key must not duplicate financial effects.
- Every committed financial or inventory movement must have traceable evidence.

## 7. Result model

Each invariant evaluation should return:
- `invariant_id`
- `status`: `PASS`, `FAIL`, `NOT_APPLICABLE`, `UNVERIFIED`, or `ERROR`
- `severity`
- `expected`
- `actual`
- `policy_version`
- `entity_references`
- `evidence_references`
- `evaluated_at`

`UNVERIFIED` is not a pass.

## 8. Testing

Every invariant needs:
- Positive test
- Negative test
- Boundary-value test
- Missing-data test
- Relevant concurrency test
- Regression test
