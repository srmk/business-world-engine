"""Safe parsers for CSV, Excel (.xlsx), and JSON import files."""

import csv
import io
import json
from typing import Any

from openpyxl import load_workbook

from integrations.file_import.safety import MAX_IMPORT_ROWS, UnsafeFileError


def parse_csv_bytes(payload: bytes) -> tuple[list[str], list[dict[str, Any]]]:
    """Parse UTF-8 CSV bytes into header names and row dictionaries."""
    text = payload.decode("utf-8-sig")
    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        raise UnsafeFileError("CSV file has no header row.")

    headers = [
        str(col).strip()
        for col in reader.fieldnames
        if col is not None and str(col).strip()
    ]
    if not headers:
        raise UnsafeFileError("CSV header row contains no valid column names.")

    rows: list[dict[str, Any]] = []
    for idx, row in enumerate(reader, start=1):
        if idx > MAX_IMPORT_ROWS:
            raise UnsafeFileError(f"Import exceeds maximum row limit ({MAX_IMPORT_ROWS}).")
        cleaned = {
            (k.strip() if isinstance(k, str) else str(k)): v
            for k, v in row.items()
            if k is not None
        }
        rows.append(cleaned)
    return headers, rows


def parse_xlsx_bytes(payload: bytes) -> tuple[list[str], list[dict[str, Any]]]:
    """Parse .xlsx bytes in read-only mode into header names and row dictionaries."""
    workbook = load_workbook(filename=io.BytesIO(payload), read_only=True, data_only=True)
    try:
        sheet = workbook.active
        if sheet is None:
            raise UnsafeFileError("Excel workbook contains no active worksheet.")

        iterator = sheet.iter_rows(values_only=True)
        try:
            header_row = next(iterator)
        except StopIteration as exc:
            raise UnsafeFileError("Excel worksheet is empty.") from exc

        headers = [
            str(cell).strip() if cell is not None else ""
            for cell in header_row
        ]
        while headers and not headers[-1]:
            headers.pop()

        if not headers or any(not h for h in headers):
            raise UnsafeFileError("Excel header row contains empty column names.")

        rows: list[dict[str, Any]] = []
        for idx, values in enumerate(iterator, start=1):
            if idx > MAX_IMPORT_ROWS:
                raise UnsafeFileError(f"Import exceeds maximum row limit ({MAX_IMPORT_ROWS}).")
            if values is None or all(v is None or str(v).strip() == "" for v in values):
                continue
            row_dict = {
                headers[col_idx]: (values[col_idx] if col_idx < len(values) else None)
                for col_idx in range(len(headers))
            }
            rows.append(row_dict)
        return headers, rows
    finally:
        workbook.close()


def parse_json_bytes(payload: bytes) -> tuple[list[str], list[dict[str, Any]]]:
    """Parse JSON array or {'records': [...]} into header names and row dictionaries."""
    try:
        parsed = json.loads(payload.decode("utf-8-sig"))
    except json.JSONDecodeError as exc:
        raise UnsafeFileError(f"Invalid JSON payload: {exc.msg}") from exc

    if isinstance(parsed, dict) and isinstance(parsed.get("records"), list):
        records_raw = parsed["records"]
    elif isinstance(parsed, list):
        records_raw = parsed
    else:
        raise UnsafeFileError(
            "JSON file must be an array of objects or an object with a 'records' array."
        )

    if len(records_raw) > MAX_IMPORT_ROWS:
        raise UnsafeFileError(f"Import exceeds maximum row limit ({MAX_IMPORT_ROWS}).")

    rows: list[dict[str, Any]] = []
    header_order: list[str] = []
    seen_headers: set[str] = set()

    for item in records_raw:
        if not isinstance(item, dict):
            raise UnsafeFileError("Every record in JSON import must be a JSON object.")
        cleaned_row: dict[str, Any] = {}
        for k, v in item.items():
            key_str = str(k).strip()
            if not key_str:
                continue
            cleaned_row[key_str] = v
            if key_str not in seen_headers:
                seen_headers.add(key_str)
                header_order.append(key_str)
        rows.append(cleaned_row)

    if not header_order:
        raise UnsafeFileError("JSON import contains no fields or records.")
    return header_order, rows
