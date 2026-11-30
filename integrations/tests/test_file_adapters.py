"""Tests for file import safety, CSV/XLSX/JSON parsing, validation, and vendor stubs."""

import io
import zipfile
from decimal import Decimal

import pytest
from openpyxl import Workbook

from integrations.base.contracts import DiscoveredSchema
from integrations.base.registry import get_adapter
from integrations.file_import.adapter import FileImportAdapter
from integrations.file_import.safety import UnsafeFileError


def _make_xlsx_bytes(rows: list[list[object]]) -> bytes:
    wb = Workbook()
    ws = wb.active
    assert ws is not None
    for row in rows:
        ws.append(row)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_csv_adapter_discovers_normalizes_and_validates() -> None:
    adapter = FileImportAdapter("csv_file")
    csv_bytes = (
        b"sku_id,product_name,list_price,currency,channel,updated_at\n"
        b"PR-1,Running Shoe,129.99,usd,web,2026-11-30T08:00:00Z\n"
    )
    schema = adapter.discover_schema(csv_bytes, filename="prices.csv")
    assert isinstance(schema, DiscoveredSchema)
    assert schema.total_rows_detected == 1
    assert [f.name for f in schema.fields] == [
        "sku_id",
        "product_name",
        "list_price",
        "currency",
        "channel",
        "updated_at",
    ]

    batch = adapter.fetch_data(csv_bytes, filename="prices.csv")
    normalized = adapter.normalize(
        batch.records[0],
        {
            "source_record_id": "sku_id",
            "sku": "sku_id",
            "channel_code": "channel",
            "currency": "currency",
            "list_price": "list_price",
            "source_updated_at": "updated_at",
        },
    )
    result = adapter.validate("prices", normalized)
    assert result.ok
    assert result.canonical_record is not None
    assert result.canonical_record["list_price"] == Decimal("129.99")
    assert result.canonical_record["currency"] == "USD"


def test_xlsx_and_json_adapters_parse_cleanly() -> None:
    xlsx_adapter = FileImportAdapter("excel_file")
    xlsx_bytes = _make_xlsx_bytes(
        [
            ["record_id", "sku", "location", "qty", "updated_at"],
            ["inv-1", "SKU-100", "NYC-01", 5, "2026-11-30T09:00:00Z"],
        ]
    )
    schema = xlsx_adapter.discover_schema(xlsx_bytes, filename="inventory.xlsx")
    assert schema.total_rows_detected == 1
    assert schema.preview_rows[0]["sku"] == "SKU-100"

    json_adapter = FileImportAdapter("json_file")
    json_bytes = (
        b'{"records":[{"id":"p1","code":"SHOE-1","title":"Trail Runner"}]}'
    )
    j_schema = json_adapter.discover_schema(json_bytes, filename="products.json")
    assert j_schema.total_rows_detected == 1
    assert j_schema.preview_rows[0]["code"] == "SHOE-1"


def test_invalid_files_and_unsafe_uploads_are_rejected() -> None:
    csv_adapter = FileImportAdapter("csv_file")
    with pytest.raises(UnsafeFileError):
        csv_adapter.discover_schema(b"", filename="empty.csv")
    with pytest.raises(UnsafeFileError):
        csv_adapter.discover_schema(b"a,b\n1,2\n", filename="wrong.exe")
    with pytest.raises(UnsafeFileError):
        csv_adapter.discover_schema(b"\xff\xfe\x00\x00", filename="bad_utf8.csv")

    xlsx_adapter = FileImportAdapter("excel_file")
    with pytest.raises(UnsafeFileError):
        xlsx_adapter.discover_schema(b"not a zip", filename="fake.xlsx")

    # Reject macro-embedded .xlsx archive
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("xl/workbook.xml", "<workbook/>")
        zf.writestr("xl/vbaProject.bin", "macro")
    with pytest.raises(UnsafeFileError):
        xlsx_adapter.discover_schema(buf.getvalue(), filename="macros.xlsx")

    json_adapter = FileImportAdapter("json_file")
    with pytest.raises(UnsafeFileError):
        json_adapter.discover_schema(b"{bad json", filename="bad.json")


def test_validation_rejects_negative_money_bad_currency_and_missing_fields() -> None:
    adapter = FileImportAdapter("csv_file")
    result = adapter.validate(
        "prices",
        {
            "source_record_id": "p-1",
            "sku": "",
            "channel_code": "WEB",
            "currency": "US1",
            "list_price": "-10.50",
            "source_updated_at": "not-a-date",
        },
    )
    assert not result.ok
    fields = {issue.field_name for issue in result.issues}
    assert {"sku", "currency", "list_price", "source_updated_at"}.issubset(fields)


def test_unconfigured_vendor_adapters_never_fake_success() -> None:
    rest_adapter = get_adapter("rest_api")
    health = rest_adapter.test_connection()
    assert not health.ok
    assert health.status == "unconfigured"
    with pytest.raises(NotImplementedError):
        rest_adapter.fetch_data(b"")
