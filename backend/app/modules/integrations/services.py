"""Application service for Integration Center sources, uploads, mappings, and imports."""

import uuid
from typing import Any, cast

from sqlalchemy.orm import Session

from backend.app.core.exceptions import ConflictError, NotFoundError, ValidationAppError
from backend.app.infrastructure.db.base import utc_now
from backend.app.infrastructure.storage.local import LocalObjectStorage
from backend.app.modules.canonical_data.quality import evaluate_data_quality
from backend.app.modules.canonical_data.repositories import CanonicalDataRepository
from backend.app.modules.canonical_data.schemas import DataQualityReportResponse
from backend.app.modules.identity.dependencies import RequestAuthContext
from backend.app.modules.integrations.repositories import IntegrationRepository
from backend.app.modules.integrations.schemas import (
    ConnectionTestResponse,
    FieldMappingResponse,
    FieldMappingUpsertRequest,
    ImportExecuteRequest,
    IntegrationCreateRequest,
    IntegrationResponse,
    SyncErrorResponse,
    SyncRunDetailResponse,
    SyncRunResponse,
    UploadPreviewResponse,
)
from backend.app.modules.tenants.repositories import AuditLogRepository
from integrations.base.canonical_schemas import (
    CANONICAL_DOMAIN_SPECS,
    CANONICAL_SCHEMA_VERSION,
)
from integrations.base.contracts import CanonicalDomain, SourceType
from integrations.base.registry import get_adapter
from integrations.file_import.adapter import FileImportAdapter
from integrations.file_import.safety import UnsafeFileError


def _suggest_mapping(
    canonical_domain: CanonicalDomain, detected_field_names: list[str]
) -> dict[str, str]:
    """Auto-suggest canonical->source field mapping by normalized name match."""
    normalized_lookup = {
        name.strip().lower().replace(" ", "_").replace("-", "_"): name
        for name in detected_field_names
    }
    suggested: dict[str, str] = {}
    for spec in CANONICAL_DOMAIN_SPECS[canonical_domain]:
        if spec.name in normalized_lookup:
            suggested[spec.name] = normalized_lookup[spec.name]
    return suggested


def _batch_dedup_key(domain: CanonicalDomain, data: dict[str, Any]) -> str:
    """Compute canonical deduplication key within a single import batch."""
    if domain == "products":
        return str(data["source_product_id"])
    if domain == "product_variants":
        return str(data["sku"])
    if domain == "inventory":
        return f"{data['sku']}::{str(data['location_code']).upper()}"
    if domain == "promotions":
        return str(data["code"]).upper()
    if domain == "coupons":
        return str(data["code"]).upper()
    if domain == "orders":
        return str(data["source_order_id"])
    if domain == "returns":
        return str(data["source_return_id"])
    if domain == "refunds":
        return str(data["source_refund_id"])
    if domain == "loyalty_accounts":
        return str(data["external_customer_ref"])
    if domain == "loyalty_entries":
        return str(data["source_entry_id"])
    return str(data["source_record_id"])


class IntegrationService:
    """Coordinates adapter validation, tenant-scoped storage, mapping, and canonical ingestion."""

    def __init__(self, session: Session, storage: LocalObjectStorage) -> None:
        self.session = session
        self.storage = storage
        self.repo = IntegrationRepository(session)
        self.canonical = CanonicalDataRepository(session)
        self.audit = AuditLogRepository(session)

    def list_connections(self, auth: RequestAuthContext) -> list[IntegrationResponse]:
        return [
            IntegrationResponse.model_validate(item)
            for item in self.repo.list_connections(auth.tenant_id)
        ]

    def create_connection(
        self, auth: RequestAuthContext, payload: IntegrationCreateRequest
    ) -> IntegrationResponse:
        if self.repo.get_connection_by_name(auth.tenant_id, payload.name) is not None:
            raise ConflictError(f"Integration '{payload.name}' already exists.")

        conn = self.repo.create_connection(
            tenant_id=auth.tenant_id,
            name=payload.name,
            source_type=payload.source_type,
            canonical_domain=payload.canonical_domain,
            config_metadata=payload.config_metadata,
            created_by_user_id=auth.user_id,
        )
        is_file = payload.source_type in {"csv_file", "excel_file", "json_file"}
        self.repo.create_credential_ref(
            tenant_id=auth.tenant_id,
            connection_id=conn.id,
            provider="none" if is_file else "unconfigured",
            secret_ref=f"{payload.source_type}:{conn.id}",
            masked_hint="file-upload" if is_file else "requires-secret-ref",
        )
        self.audit.record(
            tenant_id=auth.tenant_id,
            actor_user_id=auth.user_id,
            action="integration.created",
            resource_type="integration_connection",
            resource_id=str(conn.id),
            correlation_id=auth.correlation_id,
            details={
                "source_type": payload.source_type,
                "canonical_domain": payload.canonical_domain,
            },
        )
        self.session.commit()
        return IntegrationResponse.model_validate(conn)

    def test_connection(
        self, auth: RequestAuthContext, connection_id: uuid.UUID
    ) -> ConnectionTestResponse:
        conn = self.repo.get_connection(auth.tenant_id, connection_id)
        if conn is None:
            raise NotFoundError("Integration connection not found.")

        adapter = get_adapter(cast(SourceType, conn.source_type))
        result = adapter.test_connection()
        conn.connection_health = result.status
        conn.last_tested_at = result.checked_at
        if result.ok:
            conn.status = "active"
        self.audit.record(
            tenant_id=auth.tenant_id,
            actor_user_id=auth.user_id,
            action="integration.tested",
            resource_type="integration_connection",
            resource_id=str(conn.id),
            correlation_id=auth.correlation_id,
            details={"health": result.status, "ok": result.ok},
        )
        self.session.commit()
        return ConnectionTestResponse(
            connection_id=conn.id,
            ok=result.ok,
            connection_health=result.status,
            message=result.message,
            checked_at=result.checked_at,
        )

    def upload_file(
        self,
        auth: RequestAuthContext,
        connection_id: uuid.UUID,
        filename: str,
        payload: bytes,
    ) -> UploadPreviewResponse:
        conn = self.repo.get_connection(auth.tenant_id, connection_id)
        if conn is None:
            raise NotFoundError("Integration connection not found.")

        adapter = get_adapter(cast(SourceType, conn.source_type))
        if not isinstance(adapter, FileImportAdapter):
            raise ValidationAppError(
                f"Source type '{conn.source_type}' does not accept direct file uploads."
            )

        try:
            discovered = adapter.discover_schema(payload, filename=filename)
        except UnsafeFileError as exc:
            raise ValidationAppError(str(exc), code="INVALID_IMPORT_FILE") from exc

        sync_run_id = uuid.uuid4()
        storage_key, digest = self.storage.put_import_file(
            tenant_id=auth.tenant_id,
            sync_run_id=sync_run_id,
            filename=filename,
            payload=payload,
        )

        detected_fields = [
            {
                "name": f.name,
                "inferred_type": f.inferred_type,
                "sample_values": f.sample_values,
            }
            for f in discovered.fields
        ]
        safe_preview = [
            {str(k): (str(v) if v is not None else None) for k, v in row.items()}
            for row in discovered.preview_rows
        ]
        sync_run = self.repo.create_sync_run(
            sync_run_id=sync_run_id,
            tenant_id=auth.tenant_id,
            connection_id=conn.id,
            schema_version=CANONICAL_SCHEMA_VERSION,
            source_filename=filename,
            storage_key=storage_key,
            file_sha256=digest,
            detected_fields=detected_fields,
            preview_rows=safe_preview,
            total_rows=discovered.total_rows_detected,
            created_by_user_id=auth.user_id,
        )
        suggested = _suggest_mapping(
            cast(CanonicalDomain, conn.canonical_domain),
            [f.name for f in discovered.fields],
        )

        self.audit.record(
            tenant_id=auth.tenant_id,
            actor_user_id=auth.user_id,
            action="integration.file_uploaded",
            resource_type="integration_sync_run",
            resource_id=str(sync_run.id),
            correlation_id=auth.correlation_id,
            details={"filename": filename, "rows": discovered.total_rows_detected},
        )
        self.session.commit()
        return UploadPreviewResponse(
            sync_run_id=sync_run.id,
            connection_id=conn.id,
            source_filename=filename,
            file_sha256=digest,
            total_rows=discovered.total_rows_detected,
            detected_fields=detected_fields,
            preview_rows=safe_preview,
            suggested_mapping=suggested,
        )

    def get_mappings(
        self, auth: RequestAuthContext, connection_id: uuid.UUID
    ) -> list[FieldMappingResponse]:
        conn = self.repo.get_connection(auth.tenant_id, connection_id)
        if conn is None:
            raise NotFoundError("Integration connection not found.")
        return [
            FieldMappingResponse.model_validate(item)
            for item in self.repo.list_mappings(auth.tenant_id, connection_id)
        ]

    def save_mapping(
        self,
        auth: RequestAuthContext,
        connection_id: uuid.UUID,
        payload: FieldMappingUpsertRequest,
    ) -> FieldMappingResponse:
        conn = self.repo.get_connection(auth.tenant_id, connection_id)
        if conn is None:
            raise NotFoundError("Integration connection not found.")

        domain = cast(CanonicalDomain, conn.canonical_domain)
        specs = CANONICAL_DOMAIN_SPECS[domain]
        allowed_fields = {spec.name for spec in specs}
        required_fields = {spec.name for spec in specs if spec.required}

        unknown_targets = sorted(set(payload.mapping_rules.keys()) - allowed_fields)
        if unknown_targets:
            raise ValidationAppError(
                message="Mapping references unknown canonical target fields.",
                code="INVALID_MAPPING_TARGET",
                details=[
                    {"field": name, "error": "Unknown canonical field"}
                    for name in unknown_targets
                ],
            )

        cleaned_rules = {
            target: source.strip()
            for target, source in payload.mapping_rules.items()
            if source.strip()
        }
        missing_required = sorted(required_fields - set(cleaned_rules.keys()))
        if missing_required:
            raise ValidationAppError(
                message="Mapping is missing required canonical fields.",
                code="MISSING_REQUIRED_MAPPING",
                details=[
                    {"field": name, "error": "Required mapping missing"}
                    for name in missing_required
                ],
            )

        mapping = self.repo.create_mapping_version(
            tenant_id=auth.tenant_id,
            connection_id=conn.id,
            canonical_domain=domain,
            schema_version=CANONICAL_SCHEMA_VERSION,
            mapping_rules=cleaned_rules,
        )
        self.audit.record(
            tenant_id=auth.tenant_id,
            actor_user_id=auth.user_id,
            action="integration.mapping_saved",
            resource_type="integration_field_mapping",
            resource_id=str(mapping.id),
            correlation_id=auth.correlation_id,
            details={"version": mapping.version, "domain": domain},
        )
        self.session.commit()
        return FieldMappingResponse.model_validate(mapping)

    def execute_import(
        self,
        auth: RequestAuthContext,
        connection_id: uuid.UUID,
        payload: ImportExecuteRequest,
    ) -> SyncRunDetailResponse:
        conn = self.repo.get_connection(auth.tenant_id, connection_id)
        if conn is None:
            raise NotFoundError("Integration connection not found.")

        sync_run = self.repo.get_sync_run(auth.tenant_id, payload.sync_run_id)
        if sync_run is None or sync_run.connection_id != conn.id:
            raise NotFoundError("Sync run not found for this integration.")
        if sync_run.storage_key is None:
            raise ConflictError("No uploaded source file found for this sync run.")
        if sync_run.status in {"completed", "completed_with_errors"}:
            raise ConflictError("This sync run has already been executed.")

        mapping = self.repo.get_active_mapping(auth.tenant_id, conn.id)
        if mapping is None:
            raise ConflictError("Configure and save a field mapping before executing import.")

        adapter = get_adapter(cast(SourceType, conn.source_type))
        if not isinstance(adapter, FileImportAdapter):
            raise ValidationAppError("Adapter does not support file execution.")

        raw_bytes = self.storage.read_bytes(auth.tenant_id, sync_run.storage_key)
        batch = adapter.fetch_data(raw_bytes, filename=sync_run.source_filename)

        sync_run.status = "running"
        sync_run.started_at = utc_now()
        sync_run.mapping_version = mapping.version

        domain = cast(CanonicalDomain, conn.canonical_domain)
        seen_keys: set[str] = set()
        accepted = 0
        rejected = 0
        latest_source_ts = None

        for row_num, raw_row in enumerate(batch.records, start=1):
            normalized = adapter.normalize(raw_row, mapping.mapping_rules)
            result = adapter.validate(domain, normalized)

            if not result.ok or result.canonical_record is None:
                rejected += 1
                for issue in result.issues:
                    self.repo.add_sync_error(
                        tenant_id=auth.tenant_id,
                        sync_run_id=sync_run.id,
                        row_number=row_num,
                        field_name=issue.field_name,
                        error_code=issue.error_code,
                        message=issue.message,
                        raw_excerpt={str(k): str(v)[:120] for k, v in list(raw_row.items())[:8]},
                    )
                continue

            canonical_rec = result.canonical_record
            dedup_key = _batch_dedup_key(domain, canonical_rec)
            if dedup_key in seen_keys:
                rejected += 1
                self.repo.add_sync_error(
                    tenant_id=auth.tenant_id,
                    sync_run_id=sync_run.id,
                    row_number=row_num,
                    field_name=None,
                    error_code="DUPLICATE_RECORD_IN_BATCH",
                    message=f"Duplicate key '{dedup_key}' found within the same import batch.",
                    raw_excerpt={str(k): str(v)[:120] for k, v in list(raw_row.items())[:8]},
                )
                continue

            seen_keys.add(dedup_key)
            self._persist_canonical(
                tenant_id=auth.tenant_id,
                source_system=conn.name,
                sync_run_id=sync_run.id,
                mapping_version=mapping.version,
                domain=domain,
                canonical_rec=canonical_rec,
                raw_row=raw_row,
            )
            accepted += 1

            ts_fields = (
                "source_updated_at",
                "ordered_at",
                "returned_at",
                "refunded_at",
                "occurred_at",
            )
            for ts_field in ts_fields:
                ts_val = canonical_rec.get(ts_field)
                if ts_val is not None and (latest_source_ts is None or ts_val > latest_source_ts):
                    latest_source_ts = ts_val

        now = utc_now()
        sync_run.total_rows = len(batch.records)
        sync_run.processed_rows = len(batch.records)
        sync_run.accepted_rows = accepted
        sync_run.rejected_rows = rejected
        sync_run.progress_percent = 100
        sync_run.source_cutoff_at = latest_source_ts or batch.source_cutoff_at
        sync_run.completed_at = now
        if accepted == 0 and rejected > 0:
            sync_run.status = "failed"
        elif rejected > 0:
            sync_run.status = "completed_with_errors"
        else:
            sync_run.status = "completed"

        if accepted > 0:
            conn.last_successful_sync_at = now
            conn.connection_health = "healthy"
            conn.status = "active"

        self.audit.record(
            tenant_id=auth.tenant_id,
            actor_user_id=auth.user_id,
            action="integration.import_executed",
            resource_type="integration_sync_run",
            resource_id=str(sync_run.id),
            correlation_id=auth.correlation_id,
            details={
                "status": sync_run.status,
                "accepted": accepted,
                "rejected": rejected,
                "mapping_version": mapping.version,
            },
        )
        self.session.commit()
        return self.get_sync_run_detail(auth, sync_run.id)

    def _persist_canonical(
        self,
        tenant_id: uuid.UUID,
        source_system: str,
        sync_run_id: uuid.UUID,
        mapping_version: int,
        domain: CanonicalDomain,
        canonical_rec: dict[str, Any],
        raw_row: dict[str, Any],
    ) -> None:
        if domain == "products":
            self.canonical.upsert_product(
                tenant_id, source_system, sync_run_id, mapping_version, canonical_rec, raw_row
            )
        elif domain == "product_variants":
            self.canonical.upsert_variant(
                tenant_id, source_system, sync_run_id, mapping_version, canonical_rec, raw_row
            )
        elif domain == "inventory":
            self.canonical.upsert_inventory(
                tenant_id, source_system, sync_run_id, mapping_version, canonical_rec, raw_row
            )
        elif domain == "prices":
            self.canonical.upsert_price(
                tenant_id, source_system, sync_run_id, mapping_version, canonical_rec, raw_row
            )
        elif domain == "promotions":
            self.canonical.upsert_promotion(
                tenant_id, source_system, sync_run_id, mapping_version, canonical_rec, raw_row
            )
        elif domain == "coupons":
            self.canonical.upsert_coupon(
                tenant_id, source_system, sync_run_id, mapping_version, canonical_rec, raw_row
            )
        elif domain == "orders":
            self.canonical.upsert_order(
                tenant_id, source_system, sync_run_id, mapping_version, canonical_rec, raw_row
            )
        elif domain == "returns":
            self.canonical.upsert_return(
                tenant_id, source_system, sync_run_id, mapping_version, canonical_rec, raw_row
            )
        elif domain == "refunds":
            self.canonical.upsert_refund(
                tenant_id, source_system, sync_run_id, mapping_version, canonical_rec, raw_row
            )
        elif domain == "loyalty_accounts":
            self.canonical.upsert_loyalty_account(
                tenant_id, source_system, sync_run_id, mapping_version, canonical_rec, raw_row
            )
        elif domain == "loyalty_entries":
            self.canonical.upsert_loyalty_entry(
                tenant_id, source_system, sync_run_id, mapping_version, canonical_rec, raw_row
            )

    def list_sync_runs(
        self, auth: RequestAuthContext, connection_id: uuid.UUID
    ) -> list[SyncRunResponse]:
        conn = self.repo.get_connection(auth.tenant_id, connection_id)
        if conn is None:
            raise NotFoundError("Integration connection not found.")
        return [
            SyncRunResponse.model_validate(item)
            for item in self.repo.list_sync_runs(auth.tenant_id, connection_id)
        ]

    def get_sync_run_detail(
        self, auth: RequestAuthContext, sync_run_id: uuid.UUID
    ) -> SyncRunDetailResponse:
        run = self.repo.get_sync_run(auth.tenant_id, sync_run_id)
        if run is None:
            raise NotFoundError("Integration sync run not found.")
        errors = [
            SyncErrorResponse.model_validate(err)
            for err in self.repo.list_sync_errors(auth.tenant_id, sync_run_id)
        ]
        summary = SyncRunResponse.model_validate(run)
        return SyncRunDetailResponse(
            **summary.model_dump(),
            detected_fields=run.detected_fields,
            preview_rows=run.preview_rows,
            errors=errors,
        )

    def get_connection_data_quality(
        self, auth: RequestAuthContext, connection_id: uuid.UUID
    ) -> DataQualityReportResponse:
        conn = self.repo.get_connection(auth.tenant_id, connection_id)
        if conn is None:
            raise NotFoundError("Integration connection not found.")
        return evaluate_data_quality(self.session, auth.tenant_id, connection_id=connection_id)
