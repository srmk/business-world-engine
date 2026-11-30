"""Application service for canonical data inspection and immutable snapshots."""

import hashlib
import json
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.core.exceptions import ConflictError, NotFoundError
from backend.app.modules.businesses.repositories import BusinessProfileRepository
from backend.app.modules.canonical_data.quality import evaluate_data_quality
from backend.app.modules.canonical_data.repositories import (
    CanonicalDataRepository,
    SnapshotRepository,
)
from backend.app.modules.canonical_data.schemas import (
    CanonicalDomainSchemaResponse,
    CanonicalFieldSpecResponse,
    CanonicalSummaryResponse,
    DataQualityReportResponse,
    SnapshotCreateRequest,
    SnapshotResponse,
)
from backend.app.modules.identity.dependencies import RequestAuthContext
from backend.app.modules.integrations.models import IntegrationSyncRun
from backend.app.modules.tenants.repositories import AuditLogRepository
from integrations.base.canonical_schemas import (
    CANONICAL_DOMAIN_SPECS,
    CANONICAL_SCHEMA_VERSION,
)


class CanonicalDataService:
    """Manages canonical schema discovery, quality metrics, and immutable snapshots."""

    def __init__(self, session: Session) -> None:
        self.session = session
        self.canonical = CanonicalDataRepository(session)
        self.snapshots = SnapshotRepository(session)
        self.profiles = BusinessProfileRepository(session)
        self.audit = AuditLogRepository(session)

    def list_domain_schemas(self) -> list[CanonicalDomainSchemaResponse]:
        return [
            CanonicalDomainSchemaResponse(
                domain=domain,
                schema_version=CANONICAL_SCHEMA_VERSION,
                fields=[
                    CanonicalFieldSpecResponse(
                        name=spec.name,
                        field_type=spec.field_type,
                        required=spec.required,
                        description=spec.description,
                    )
                    for spec in specs
                ],
            )
            for domain, specs in CANONICAL_DOMAIN_SPECS.items()
        ]

    def get_data_quality(self, auth: RequestAuthContext) -> DataQualityReportResponse:
        return evaluate_data_quality(self.session, auth.tenant_id)

    def get_summary(self, auth: RequestAuthContext) -> CanonicalSummaryResponse:
        return CanonicalSummaryResponse(
            tenant_id=auth.tenant_id,
            domain_counts=self.canonical.get_domain_counts(auth.tenant_id),
            sample_skus=self.canonical.list_sample_skus(auth.tenant_id),
        )

    def list_snapshots(self, auth: RequestAuthContext) -> list[SnapshotResponse]:
        return [
            SnapshotResponse.model_validate(item)
            for item in self.snapshots.list_for_tenant(auth.tenant_id)
        ]

    def get_snapshot(self, auth: RequestAuthContext, snapshot_id: uuid.UUID) -> SnapshotResponse:
        snapshot = self.snapshots.get_by_id(auth.tenant_id, snapshot_id)
        if snapshot is None:
            raise NotFoundError("Digital Twin snapshot not found.")
        return SnapshotResponse.model_validate(snapshot)

    def create_snapshot(
        self, auth: RequestAuthContext, payload: SnapshotCreateRequest
    ) -> SnapshotResponse:
        quality = evaluate_data_quality(self.session, auth.tenant_id)
        total_records = sum(quality.domain_coverage.values())
        if total_records == 0:
            raise ConflictError(
                "Import canonical retail data before creating a Digital Twin snapshot."
            )

        sync_runs = list(
            self.session.scalars(
                select(IntegrationSyncRun)
                .where(
                    IntegrationSyncRun.tenant_id == auth.tenant_id,
                    IntegrationSyncRun.accepted_rows > 0,
                )
                .order_by(IntegrationSyncRun.completed_at.asc(), IntegrationSyncRun.id.asc())
            ).all()
        )
        sync_ids = [str(run.id) for run in sync_runs]
        file_hashes = [run.file_sha256 or "" for run in sync_runs]

        hash_input = json.dumps(
            {
                "tenant_id": str(auth.tenant_id),
                "schema_version": CANONICAL_SCHEMA_VERSION,
                "sync_run_ids": sync_ids,
                "file_hashes": file_hashes,
                "domain_counts": quality.domain_coverage,
            },
            sort_keys=True,
        ).encode("utf-8")
        content_hash = hashlib.sha256(hash_input).hexdigest()

        profile = self.profiles.get_by_tenant(auth.tenant_id)
        currency = profile.default_currency if profile else "USD"
        tz = profile.timezone if profile else "UTC"

        has_core = (
            quality.domain_coverage.get("product_variants", 0) > 0
            and quality.domain_coverage.get("inventory", 0) > 0
            and quality.domain_coverage.get("prices", 0) > 0
        )
        if quality.temporal_warnings:
            snap_status = "stale_warning"
        elif not has_core:
            snap_status = "incomplete"
        else:
            snap_status = "ready"

        snapshot = self.snapshots.create(
            tenant_id=auth.tenant_id,
            name=payload.name,
            status=snap_status,
            content_hash=content_hash,
            included_sync_run_ids=sync_ids,
            source_cutoff_at=quality.last_successful_sync_at,
            temporal_warnings=[
                w.model_dump(mode="json") for w in quality.temporal_warnings
            ],
            data_quality_summary={
                "completeness_pct": quality.required_field_completeness_pct,
                "rejection_rate_pct": quality.record_rejection_rate_pct,
                "referential_issue_count": len(quality.referential_integrity_issues),
                "referential_issues": [
                    issue.model_dump(mode="json")
                    for issue in quality.referential_integrity_issues
                ],
            },
            domain_counts=quality.domain_coverage,
            currency_assumptions=currency,
            timezone_assumptions=tz,
            created_by_user_id=auth.user_id,
        )
        self.audit.record(
            tenant_id=auth.tenant_id,
            actor_user_id=auth.user_id,
            action="snapshot.created",
            resource_type="digital_twin_snapshot",
            resource_id=str(snapshot.id),
            correlation_id=auth.correlation_id,
            details={"content_hash": content_hash, "status": snap_status},
        )
        self.session.commit()
        return SnapshotResponse.model_validate(snapshot)
