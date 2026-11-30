# Database Design — Initial Relational Model

Use PostgreSQL. Use UUID primary keys unless a documented reason requires otherwise. Tenant-owned records should include `tenant_id` and appropriate tenant-scoped constraints.

## 1. Identity and tenancy

- `tenants`
- `users`
- `tenant_memberships`
- `roles`
- `permissions`
- `audit_logs`

## 2. Business structure

- `business_profiles`
- `business_locations`
- `sales_channels`
- `warehouses`
- `channel_locations`

## 3. Integrations and canonical data

- `integration_connections`
- `integration_credentials_refs`
- `integration_field_mappings`
- `integration_sync_runs`
- `integration_sync_errors`
- `products`
- `product_variants`
- `inventory_positions`
- `inventory_reservations`
- `prices`
- `promotions`
- `coupons`
- `orders`
- `order_lines`
- `returns`
- `refunds`
- `loyalty_accounts`
- `loyalty_entries`

## 4. Configuration and campaigns

- `business_configurations`
- `business_configuration_versions`
- `campaigns`
- `campaign_versions`

Configuration versions should be immutable after publication. Drafts may be edited; published versions should be superseded by a new version.

## 5. AI and simulation

- `customer_personas`
- `persona_versions`
- `scenario_definitions`
- `scenario_versions`
- `digital_twin_snapshots`
- `simulation_configurations`
- `simulation_runs`
- `simulation_actor_instances`
- `simulation_commands`
- `simulation_events`
- `simulation_checkpoints`

## 6. Verification and reporting

- `invariant_definitions`
- `invariant_results`
- `simulation_findings`
- `finding_evidence`
- `finding_history`
- `readiness_assessments`
- `reports`
- `report_artifacts`

## 7. Important relationships

- Tenant has many users, locations, channels, integrations and configurations.
- A channel may be associated with one or more locations according to the retailer's operating model.
- A campaign has many immutable versions.
- A simulation run references exactly one campaign version, configuration version and Digital Twin snapshot.
- A simulation run has many scenario executions, actor instances, events and invariant results.
- A finding belongs to a simulation run and may link to multiple evidence artifacts.
- Retests should link to the original finding or finding family.

## 8. Data integrity

- Use foreign keys and tenant-scoped uniqueness constraints.
- Use database transactions for inventory reservation and order state transitions.
- Use optimistic concurrency or row-level locking where appropriate.
- Use decimal types for currency.
- Add indexes for tenant, simulation run, status, timestamps and commonly queried foreign keys.
- Define retention and deletion policies before storing large event/evidence payloads.
- Do not store API secrets directly in ordinary application tables. Store secret-manager references.
