"""FileImportAdapter implementing the IntegrationAdapter contract for CSV, Excel, and JSON."""

from datetime import UTC, datetime
from typing import Any, Literal

from integrations.base.canonical_schemas import (
    CANONICAL_SCHEMA_VERSION,
    validate_canonical_record,
)
from integrations.base.contracts import (
    AdapterConnectionResult,
    CanonicalDomain,
    DiscoveredField,
    DiscoveredSchema,
    IntegrationAdapter,
    NormalizedResult,
    SyncBatch,
    SyncMetadata,
)
from integrations.file_import.parsers import (
    parse_csv_bytes,
    parse_json_bytes,
    parse_xlsx_bytes,
)
from integrations.file_import.safety import validate_upload_bytes

FileFormat = Literal["csv_file", "excel_file", "json_file"]

_EXT_MAP: dict[FileFormat, str] = {
    "csv_file": ".csv",
    "excel_file": ".xlsx",
    "json_file": ".json",
}


class FileImportAdapter(IntegrationAdapter):
    """Adapter handling validated local/uploaded CSV, Excel (.xlsx), and JSON imports."""

    def __init__(self, source_type: FileFormat) -> None:
        self.source_type = source_type
        self.expected_extension = _EXT_MAP[source_type]

    def test_connection(self) -> AdapterConnectionResult:
        return AdapterConnectionResult(
            ok=True,
            status="healthy",
            message=f"File import adapter ({self.source_type}) is ready for uploads.",
            checked_at=datetime.now(UTC),
        )

    def _parse(
        self, payload: bytes, filename: str | None
    ) -> tuple[list[str], list[dict[str, Any]]]:
        validate_upload_bytes(payload, self.expected_extension, filename=filename)
        if self.source_type == "csv_file":
            return parse_csv_bytes(payload)
        if self.source_type == "excel_file":
            return parse_xlsx_bytes(payload)
        return parse_json_bytes(payload)

    def discover_schema(self, payload: bytes, filename: str | None = None) -> DiscoveredSchema:
        headers, rows = self._parse(payload, filename=filename)
        preview = rows[:10]
        discovered: list[DiscoveredField] = []
        for col in headers:
            samples: list[str] = []
            inferred = "string"
            for row in preview:
                val = row.get(col)
                if val is not None and str(val).strip() != "":
                    if len(samples) < 3:
                        samples.append(str(val)[:80])
                    if isinstance(val, bool):
                        inferred = "boolean"
                    elif isinstance(val, (int, float)):
                        inferred = "number"
            discovered.append(
                DiscoveredField(name=col, inferred_type=inferred, sample_values=samples)
            )
        return DiscoveredSchema(
            fields=discovered,
            preview_rows=preview,
            total_rows_detected=len(rows),
        )

    def fetch_data(
        self,
        payload: bytes,
        filename: str | None = None,
        cursor: str | None = None,
        since: datetime | None = None,
    ) -> SyncBatch:
        del cursor, since
        _, rows = self._parse(payload, filename=filename)
        return SyncBatch(
            records=rows,
            next_cursor=None,
            source_cutoff_at=datetime.now(UTC),
        )

    def normalize(
        self,
        record: dict[str, Any],
        mapping_rules: dict[str, str],
    ) -> dict[str, Any]:
        """Map source columns to canonical fields using {canonical_field: source_field}."""
        normalized: dict[str, Any] = {}
        for canonical_field, source_field in mapping_rules.items():
            if source_field in record:
                normalized[canonical_field] = record[source_field]
        return normalized

    def validate(
        self,
        canonical_domain: CanonicalDomain,
        normalized_record: dict[str, Any],
    ) -> NormalizedResult:
        return validate_canonical_record(canonical_domain, normalized_record)

    def get_sync_metadata(self) -> SyncMetadata:
        return SyncMetadata(
            adapter_name=f"file_import.{self.source_type}",
            adapter_version="1.0.0",
            schema_version=CANONICAL_SCHEMA_VERSION,
            read_only=True,
        )
