"""Tenant-scoped repositories for IntegrationConnection, mappings, sync runs, and errors."""

import uuid
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.app.modules.integrations.models import (
    IntegrationConnection,
    IntegrationCredentialRef,
    IntegrationFieldMapping,
    IntegrationSyncError,
    IntegrationSyncRun,
)


class IntegrationRepository:
    """Persistence operations strictly scoped to tenant_id."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def list_connections(self, tenant_id: uuid.UUID) -> list[IntegrationConnection]:
        stmt = (
            select(IntegrationConnection)
            .where(IntegrationConnection.tenant_id == tenant_id)
            .order_by(IntegrationConnection.created_at.desc())
        )
        return list(self.session.scalars(stmt).all())

    def get_connection(
        self, tenant_id: uuid.UUID, connection_id: uuid.UUID
    ) -> IntegrationConnection | None:
        stmt = select(IntegrationConnection).where(
            IntegrationConnection.tenant_id == tenant_id,
            IntegrationConnection.id == connection_id,
        )
        return self.session.scalar(stmt)

    def get_connection_by_name(
        self, tenant_id: uuid.UUID, name: str
    ) -> IntegrationConnection | None:
        stmt = select(IntegrationConnection).where(
            IntegrationConnection.tenant_id == tenant_id,
            IntegrationConnection.name == name.strip(),
        )
        return self.session.scalar(stmt)

    def create_connection(
        self,
        tenant_id: uuid.UUID,
        name: str,
        source_type: str,
        canonical_domain: str,
        config_metadata: dict[str, Any],
        created_by_user_id: uuid.UUID,
    ) -> IntegrationConnection:
        conn = IntegrationConnection(
            tenant_id=tenant_id,
            name=name.strip(),
            source_type=source_type,
            canonical_domain=canonical_domain,
            status="configured",
            connection_health="unknown",
            config_metadata=config_metadata,
            created_by_user_id=created_by_user_id,
        )
        self.session.add(conn)
        self.session.flush()
        return conn

    def create_credential_ref(
        self,
        tenant_id: uuid.UUID,
        connection_id: uuid.UUID,
        provider: str,
        secret_ref: str,
        masked_hint: str | None = None,
    ) -> IntegrationCredentialRef:
        ref = IntegrationCredentialRef(
            tenant_id=tenant_id,
            connection_id=connection_id,
            provider=provider,
            secret_ref=secret_ref,
            masked_hint=masked_hint,
        )
        self.session.add(ref)
        self.session.flush()
        return ref

    def list_mappings(
        self, tenant_id: uuid.UUID, connection_id: uuid.UUID
    ) -> list[IntegrationFieldMapping]:
        stmt = (
            select(IntegrationFieldMapping)
            .where(
                IntegrationFieldMapping.tenant_id == tenant_id,
                IntegrationFieldMapping.connection_id == connection_id,
            )
            .order_by(IntegrationFieldMapping.version.desc())
        )
        return list(self.session.scalars(stmt).all())

    def get_active_mapping(
        self, tenant_id: uuid.UUID, connection_id: uuid.UUID
    ) -> IntegrationFieldMapping | None:
        stmt = (
            select(IntegrationFieldMapping)
            .where(
                IntegrationFieldMapping.tenant_id == tenant_id,
                IntegrationFieldMapping.connection_id == connection_id,
                IntegrationFieldMapping.is_active.is_(True),
            )
            .order_by(IntegrationFieldMapping.version.desc())
        )
        return self.session.scalar(stmt)

    def create_mapping_version(
        self,
        tenant_id: uuid.UUID,
        connection_id: uuid.UUID,
        canonical_domain: str,
        schema_version: str,
        mapping_rules: dict[str, str],
    ) -> IntegrationFieldMapping:
        max_ver = int(
            self.session.scalar(
                select(func.max(IntegrationFieldMapping.version)).where(
                    IntegrationFieldMapping.tenant_id == tenant_id,
                    IntegrationFieldMapping.connection_id == connection_id,
                )
            )
            or 0
        )
        for existing in self.list_mappings(tenant_id, connection_id):
            existing.is_active = False

        mapping = IntegrationFieldMapping(
            tenant_id=tenant_id,
            connection_id=connection_id,
            canonical_domain=canonical_domain,
            version=max_ver + 1,
            schema_version=schema_version,
            mapping_rules=mapping_rules,
            is_active=True,
        )
        self.session.add(mapping)
        self.session.flush()
        return mapping

    def create_sync_run(
        self,
        sync_run_id: uuid.UUID,
        tenant_id: uuid.UUID,
        connection_id: uuid.UUID,
        schema_version: str,
        source_filename: str,
        storage_key: str,
        file_sha256: str,
        detected_fields: list[dict[str, Any]],
        preview_rows: list[dict[str, Any]],
        total_rows: int,
        created_by_user_id: uuid.UUID,
    ) -> IntegrationSyncRun:
        run = IntegrationSyncRun(
            id=sync_run_id,
            tenant_id=tenant_id,
            connection_id=connection_id,
            schema_version=schema_version,
            status="uploaded",
            source_filename=source_filename,
            storage_key=storage_key,
            file_sha256=file_sha256,
            detected_fields=detected_fields,
            preview_rows=preview_rows,
            total_rows=total_rows,
            processed_rows=0,
            accepted_rows=0,
            rejected_rows=0,
            progress_percent=0,
            created_by_user_id=created_by_user_id,
        )
        self.session.add(run)
        self.session.flush()
        return run

    def get_sync_run(
        self, tenant_id: uuid.UUID, sync_run_id: uuid.UUID
    ) -> IntegrationSyncRun | None:
        stmt = select(IntegrationSyncRun).where(
            IntegrationSyncRun.tenant_id == tenant_id,
            IntegrationSyncRun.id == sync_run_id,
        )
        return self.session.scalar(stmt)

    def list_sync_runs(
        self, tenant_id: uuid.UUID, connection_id: uuid.UUID
    ) -> list[IntegrationSyncRun]:
        stmt = (
            select(IntegrationSyncRun)
            .where(
                IntegrationSyncRun.tenant_id == tenant_id,
                IntegrationSyncRun.connection_id == connection_id,
            )
            .order_by(IntegrationSyncRun.created_at.desc())
        )
        return list(self.session.scalars(stmt).all())

    def add_sync_error(
        self,
        tenant_id: uuid.UUID,
        sync_run_id: uuid.UUID,
        row_number: int,
        field_name: str | None,
        error_code: str,
        message: str,
        raw_excerpt: dict[str, Any],
    ) -> IntegrationSyncError:
        err = IntegrationSyncError(
            tenant_id=tenant_id,
            sync_run_id=sync_run_id,
            row_number=row_number,
            field_name=field_name,
            error_code=error_code,
            message=message[:500],
            raw_excerpt=raw_excerpt,
        )
        self.session.add(err)
        self.session.flush()
        return err

    def list_sync_errors(
        self, tenant_id: uuid.UUID, sync_run_id: uuid.UUID
    ) -> list[IntegrationSyncError]:
        stmt = (
            select(IntegrationSyncError)
            .where(
                IntegrationSyncError.tenant_id == tenant_id,
                IntegrationSyncError.sync_run_id == sync_run_id,
            )
            .order_by(IntegrationSyncError.row_number.asc(), IntegrationSyncError.created_at.asc())
        )
        return list(self.session.scalars(stmt).all())
