# Integration and Data Ingestion Design

## 1. Goals

Connect retailer data safely and normalize it into the canonical domain model. A connected integration is not necessarily a complete or trustworthy dataset.

## 2. Integration methods

MVP:
- CSV import
- Excel import
- JSON import

Designed extension points:
- REST APIs
- Webhooks
- Secure read-only database replica/connectors
- E-commerce platforms
- POS providers
- ERP/WMS systems
- Custom adapters

## 3. Adapter contract

Each adapter should implement a stable internal interface such as:
- `test_connection()`
- `discover_schema()`
- `fetch_data(cursor, since)`
- `normalize(record)`
- `validate(record)`
- `get_sync_metadata()`

The exact interface should be finalized in code and documented with typed contracts.

## 4. Canonical domains

Support products, variants, locations, inventory, prices, costs, promotions, coupons, orders, returns, refunds and loyalty.

## 5. Mapping workflow

1. Select integration method and data source.
2. Upload file or configure connection.
3. Inspect detected fields.
4. Map source fields to canonical fields.
5. Preview normalized records.
6. Validate required fields and relationships.
7. Show rejected rows and reasons.
8. Confirm import.
9. Record sync run and provenance.
10. Create or update a versioned snapshot.

## 6. Health and completeness

Show separate indicators:
- Connection health
- Authentication health
- Last successful sync
- Data freshness
- Required field completeness
- Referential integrity
- Record rejection rate
- Domain coverage

A missing refunds integration should mark refund scenarios as untestable or partially covered, not silently pass them.

## 7. Security

- Store secrets in a secret manager or encrypted credential service.
- Keep only secret references in ordinary application records.
- Never log authorization headers or secrets.
- Prefer read-only scopes for production source connections.
- Restrict outbound network destinations to approved hosts to reduce SSRF risk.
- Validate file size, type, encoding and content.
- Scan uploads where infrastructure supports it.

## 8. Snapshot policy

Record source sync IDs, timestamps, schema versions, mapping versions, validation results and content hashes. Simulation must reference an immutable snapshot.
