"""Adapter registry supporting MVP file imports and explicit unconfigured vendor stubs."""

from datetime import UTC, datetime
from typing import Any

from integrations.base.canonical_schemas import CANONICAL_SCHEMA_VERSION
from integrations.base.contracts import (
    AdapterConnectionResult,
    CanonicalDomain,
    DiscoveredSchema,
    IntegrationAdapter,
    NormalizedResult,
    SourceType,
    SyncBatch,
    SyncMetadata,
)
from integrations.file_import.adapter import FileImportAdapter


class UnconfiguredConnectorAdapter(IntegrationAdapter):
    """Explicit placeholder for REST/webhook/POS/ERP adapters requiring approved credentials."""

    def __init__(self, source_type: SourceType) -> None:
        self.source_type = source_type

    def test_connection(self) -> AdapterConnectionResult:
        return AdapterConnectionResult(
            ok=False,
            status="unconfigured",
            message=(
                f"Live connector '{self.source_type}' is not implemented in MVP; "
                "requires approved vendor credentials and read-only endpoint configuration."
            ),
            checked_at=datetime.now(UTC),
        )

    def discover_schema(self, payload: bytes, filename: str | None = None) -> DiscoveredSchema:
        raise NotImplementedError(
            f"Connector '{self.source_type}' does not support live schema discovery yet."
        )

    def fetch_data(
        self,
        payload: bytes,
        filename: str | None = None,
        cursor: str | None = None,
        since: datetime | None = None,
    ) -> SyncBatch:
        raise NotImplementedError(
            f"Connector '{self.source_type}' does not support live sync yet."
        )

    def normalize(
        self,
        record: dict[str, Any],
        mapping_rules: dict[str, str],
    ) -> dict[str, Any]:
        del record, mapping_rules
        raise NotImplementedError(f"Connector '{self.source_type}' normalization not configured.")

    def validate(
        self,
        canonical_domain: CanonicalDomain,
        normalized_record: dict[str, Any],
    ) -> NormalizedResult:
        del canonical_domain, normalized_record
        raise NotImplementedError(f"Connector '{self.source_type}' validation not configured.")

    def get_sync_metadata(self) -> SyncMetadata:
        return SyncMetadata(
            adapter_name=f"stub.{self.source_type}",
            adapter_version="0.1.0",
            schema_version=CANONICAL_SCHEMA_VERSION,
            read_only=True,
        )


def get_adapter(source_type: SourceType) -> IntegrationAdapter:
    """Resolve an IntegrationAdapter instance for the given source type."""
    if source_type == "csv_file":
        return FileImportAdapter("csv_file")
    if source_type == "excel_file":
        return FileImportAdapter("excel_file")
    if source_type == "json_file":
        return FileImportAdapter("json_file")
    return UnconfiguredConnectorAdapter(source_type)
