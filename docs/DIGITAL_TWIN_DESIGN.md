# Digital Twin and Simulation Runtime Design

## 1. Purpose

The Digital Twin is an isolated, executable representation of the retailer's relevant business state. It allows virtual customers and store staff to perform journeys without mutating production systems.

## 2. State model

The MVP Digital Twin should contain:
- Products and variants
- Prices and costs where available
- Store and warehouse inventory
- Reservations and allocations
- Promotions and coupons
- Carts and orders
- Returns and refunds
- Loyalty accounts and entries
- Business policies

## 3. Command model

Virtual actors use only registered commands, for example:
- `browse_products`
- `view_product`
- `add_to_cart`
- `apply_coupon`
- `redeem_points`
- `checkout`
- `reserve_stock`
- `cancel_order`
- `initiate_return`
- `issue_refund`
- `earn_points`
- `reverse_points`

Commands must have typed inputs, explicit preconditions, authorization policy and deterministic outcomes.

## 4. Actor model

An actor represents a virtual shopper or store operator. Actors execute a journey plan using approved commands. They are ordinary software processes, not necessarily LLM agents.

AI can propose journey plans. The runtime validates and executes them.

## 5. Concurrency

Inventory and checkout operations must use actual concurrent execution and transactional persistence semantics. Sequentially running two mock calls does not prove race-condition safety.

Use database transactions, row-level locks, atomic conditional updates or another proven concurrency-control mechanism. Define the expected stock policy before testing.

## 6. Event history

Record:
- Run ID and actor ID
- Scenario ID
- Command name and validated inputs
- State before and after
- Result and error code
- Event timestamp
- Correlation and causation IDs
- Relevant entity IDs

Avoid storing unnecessary personal data. Use synthetic identities.

## 7. Isolation and reproducibility

- Each run gets an isolated snapshot or isolated tenant-scoped simulation namespace.
- Record random seed, scheduler policy, actor definitions, scenario versions and configuration versions.
- Support checkpointing for long runs.
- Ensure cancellation does not leave partial inconsistent state.
- Never call production write endpoints.

## 8. MVP demonstration

Create one SKU with quantity one. Launch an online checkout actor and a POS checkout actor concurrently. Verify that the inventory transaction model allows no more than one successful sale of the final unit. Preserve both transaction traces and the invariant result.
