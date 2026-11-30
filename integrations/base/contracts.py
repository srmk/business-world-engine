"""Typed contracts implemented by all Business World Engine integration adapters."""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Literal

SourceType = Literal[
    "csv_file",
    "excel_file",
    "json_file",
    "rest_api",
    "webhook",
    "ecommerce",
    "pos",
    "erp",
    "readonly_db",
]

CanonicalDomain = Literal[
    "products",
    "product_variants",
    "inventory",
    "prices",
    "promotions",
    "coupons",
    "orders",
    "returns",
    "refunds",
    "loyalty_accounts",
    "loyalty_entries",
]


@dataclass(frozen=True)
class AdapterConnectionResult:
    """Health check result from testing an integration source."""

    ok: bool
    status: Literal["healthy", "degraded", "unavailable", "unconfigured"]
    message: str
    checked_at: datetime


@dataclass(frozen=True)
class DiscoveredField:
    """Field detected in an external source dataset or schema."""

    name: str
    inferred_type: str
    sample_values: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class DiscoveredSchema:
    """Schema discovery result with preview rows."""

    fields: list[DiscoveredField]
    preview_rows: list[dict[str, Any]]
    total_rows_detected: int


@dataclass(frozen=True)
class SyncBatch:
    """Batch of raw records fetched from a source."""

    records: list[dict[str, Any]]
    next_cursor: str | None
    source_cutoff_at: datetime | None


@dataclass(frozen=True)
class ValidationIssue:
    """Field-level validation error for a source row."""

    field_name: str
    error_code: str
    message: str


@dataclass(frozen=True)
class NormalizedResult:
    """Normalized and validated record output."""

    ok: bool
    canonical_record: dict[str, Any] | None
    issues: list[ValidationIssue] = field(default_factory=list)


@dataclass(frozen=True)
class SyncMetadata:
    """Provenance and adapter version metadata."""

    adapter_name: str
    adapter_version: str
    schema_version: str
    read_only: bool = True


class IntegrationAdapter(ABC):
    """Stable internal contract for file-based and future external connectors."""

    @abstractmethod
    def test_connection(self) -> AdapterConnectionResult:
        """Verify source readiness without writing to external systems."""

    @abstractmethod
    def discover_schema(self, payload: bytes, filename: str | None = None) -> DiscoveredSchema:
        """Inspect source fields and return bounded preview rows."""

    @abstractmethod
    def fetch_data(
        self,
        payload: bytes,
        filename: str | None = None,
        cursor: str | None = None,
        since: datetime | None = None,
    ) -> SyncBatch:
        """Read records from the source."""

    @abstractmethod
    def normalize(
        self,
        record: dict[str, Any],
        mapping_rules: dict[str, str],
    ) -> dict[str, Any]:
        """Map source fields into canonical field keys."""

    @abstractmethod
    def validate(
        self,
        canonical_domain: CanonicalDomain,
        normalized_record: dict[str, Any],
    ) -> NormalizedResult:
        """Validate normalized canonical record against strict domain schemas."""

    @abstractmethod
    def get_sync_metadata(self) -> SyncMetadata:
        """Return adapter provenance metadata."""
