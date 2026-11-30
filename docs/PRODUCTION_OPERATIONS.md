# Production Operations, Hardening & Release Runbook

## 1. Environment Configuration & Secrets

Before starting production containers via `docker-compose.prod.yml`:

1. Set `APP_ENV=production` and `DEBUG=false`.
   - `Settings.validate_security_posture()` fails fast on startup if `DEBUG=true`, `CORS_ORIGINS` contains `*`, or `JWT_SECRET_KEY` is shorter than 32 characters or retains the local dev key.
2. Provide all required production variables from a secret manager (never commit `.env` or pass secrets in `VITE_*` variables):
   - `POSTGRES_DB`, `POSTGRES_ROOT_PASSWORD`, `DATABASE_URL` (using non-superuser role `bwe_app`)
   - `REDIS_PASSWORD`, `REDIS_URL` (e.g., `redis://:<password>@redis:6379/0`)
   - `JWT_SECRET_KEY` (>= 32 high-entropy random bytes)
   - `CORS_ORIGINS` (explicit JSON array of allowed HTTPS origins)
   - `ANTHROPIC_API_KEY` (optional; deterministic fixture provider operates without external AI calls)
3. Terminate TLS (HTTPS) at your external load balancer / reverse proxy in front of the Nginx `frontend` container.

## 2. Production Deployment

```bash
docker compose -f docker-compose.prod.yml up -d --build
```

Verify service health:
```bash
curl -fsS https://<domain>/api/v1/health
curl -fsS https://<domain>/api/v1/health/ready
```

Note: In `APP_ENV=production`, Swagger/ReDoc/OpenAPI routes are disabled automatically (`docs_url=None`, `openapi_url=None`).

## 3. Database Backup & Restore

### Backup (PostgreSQL custom archive format)
```bash
docker compose -f docker-compose.prod.yml exec -T postgres \
  pg_dump -U "$POSTGRES_ROOT_USER" -d "$POSTGRES_DB" -Fc > "bwe_backup_$(date -u +%Y%m%dT%H%M%SZ).dump"
```
Also back up the artifact storage volume (`artifact_storage_prod`) alongside database snapshots so uploaded files and exported PDF/CSV artifacts remain consistent with `report_artifacts` and `integration_sync_runs` references.

### Restore Verification (test in isolated staging database first)
```bash
docker compose -f docker-compose.prod.yml exec -T postgres \
  pg_restore -U "$POSTGRES_ROOT_USER" -d "$POSTGRES_DB" --clean --if-exists < bwe_backup_YYYYMMDDTHHMMSSZ.dump
```

## 4. Database Migrations & Rollback

- Forward migration: `alembic upgrade head` (run automatically on `backend` startup before serving traffic).
- Roll back one revision:
  ```bash
  docker compose -f docker-compose.prod.yml run --rm backend alembic downgrade -1
  ```
- Roll back application images by redeploying the previous immutable image tag after running the corresponding schema downgrade (only when schema changes are backward-compatible or cleanly reversible).

## 5. Logging, Health Checks & Worker Monitoring

- Structured JSON logs (`LOG_JSON=true`) emit `correlation_id`, `tenant_id`, and `user_id` fields across API HTTP requests (`http.request`), authentication/RBAC events, rate-limit events (`rate_limit.exceeded`), and `SimulationWorker` lifecycle events.
- Secret redaction filters sensitive tokens/headers from logs.
- Worker liveness: inspect container status and `simulation_runs` queue depth (`queued` / `running` / `failed`) plus Redis list length (`LLEN bwe:simulation:jobs`).

## 6. Data Retention & Deletion Policy (Current Scope & Gaps)

- Immutable audit evidence (`audit_logs`, `business_configuration_versions`, `campaign_versions`, `simulation_runs`, `digital_twin_trace_events`, `findings`, `reports`, `report_artifacts`) is retained permanently unless a formal tenant offboarding or GDPR deletion job is executed.
- **Current operational gap**: Automated API-driven tenant purge and time-based retention expiration jobs are **not yet implemented** in code; offboarding deletion currently requires an authorized operator run against PostgreSQL + object storage scoped by `tenant_id`.
