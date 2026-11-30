# Canonical Retail Domain Model

## 1. Purpose

Retailer platforms use different names, identifiers, currencies, status codes and data structures. Business World Engine must normalize these into a stable internal domain model before simulation.

## 2. Core concepts

### Tenant and business
- `Tenant`: security and billing boundary for a retailer organization.
- `BusinessProfile`: retailer identity, industry, country, default currency and timezone.
- `BusinessLocation`: store, warehouse or fulfillment location.
- `SalesChannel`: online storefront, marketplace or physical POS channel.

### Product and inventory
- `Product`: canonical product identity.
- `SKU`: sellable stock-keeping unit and variant.
- `InventoryPosition`: quantity by SKU and location.
- `InventoryReservation`: quantity temporarily reserved for a transaction.
- `InventoryMovement`: auditable stock change.

### Pricing and promotion
- `Price`: selling price, currency, channel and effective period.
- `CostBasis`: cost inputs and source; may be incomplete or restricted.
- `Promotion`: campaign offer and eligibility conditions.
- `Coupon`: code, usage constraints and redemption history.
- `DiscountApplication`: applied discount with calculation details.

### Commerce and loyalty
- `Cart`, `CartLine`
- `Order`, `OrderLine`
- `PaymentAttempt` (simulation-only representation unless a sandbox is explicitly used)
- `Return`, `ReturnLine`
- `Refund`
- `LoyaltyAccount`, `LoyaltyEntry`

### Simulation
- `DigitalTwinSnapshot`
- `CampaignVersion`
- `BusinessConfigurationVersion`
- `Persona`
- `ScenarioDefinition`
- `SimulationRun`
- `VirtualJourney`
- `SimulationCommand`
- `SimulationEvent`
- `InvariantResult`
- `Finding`
- `EvidenceArtifact`

## 3. Normalization requirements

- Use stable internal IDs; retain source system IDs and source system names.
- SKU and location identity must be unambiguous within a tenant.
- Represent money using decimal values and ISO currency codes.
- Store timestamps in UTC and preserve source timezone when relevant.
- Distinguish on-hand, reserved, allocated, available and safety-stock quantities.
- Preserve source timestamps and ingestion timestamps.
- Preserve raw source references for audit and troubleshooting.
- Never silently merge records with conflicting identities.

## 4. Inventory terminology

A suggested model:

`available_to_sell = on_hand - active_reservations - allocated - safety_stock`

This formula is illustrative and must be configurable to the retailer's inventory policy. Do not assume all retailers use the same allocation model.

## 5. Snapshot consistency

A snapshot must record:
- Snapshot ID and tenant ID.
- Creation time and source data cut-off times.
- Included source systems and integration sync IDs.
- Dataset versions or content hashes.
- Data quality results.
- Currency and timezone assumptions.
- Canonical schema version.

Do not combine stale inventory with newer prices or promotions without making the temporal mismatch explicit.
