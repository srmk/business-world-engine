"""Upload safety validation for CSV, Excel (.xlsx), and JSON files."""

import io
import re
import zipfile
from pathlib import Path

MAX_UPLOAD_BYTES = 10 * 1024 * 1024  # 10 MB
MAX_XLSX_UNCOMPRESSED_BYTES = 50 * 1024 * 1024  # 50 MB zip-bomb limit
MAX_IMPORT_ROWS = 10_000

SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]+")


class UnsafeFileError(ValueError):
    """Raised when an uploaded file fails security or format validation."""


def sanitize_filename(filename: str) -> str:
    """Return a single-segment sanitized filename free of path traversal."""
    base = Path(filename).name.strip()
    cleaned = SAFE_FILENAME_RE.sub("_", base).strip("._")
    if not cleaned:
        return "import_upload.dat"
    return cleaned[:160]


def validate_upload_bytes(
    payload: bytes, expected_extension: str, filename: str | None = None
) -> str:
    """Validate upload byte size, extension, encoding, and zip-bomb bounds."""
    if not payload:
        raise UnsafeFileError("Uploaded file is empty.")
    if len(payload) > MAX_UPLOAD_BYTES:
        raise UnsafeFileError(
            f"Uploaded file exceeds maximum allowed size of {MAX_UPLOAD_BYTES // (1024 * 1024)} MB."
        )

    safe_name = sanitize_filename(filename or f"upload{expected_extension}")
    if filename:
        ext = Path(safe_name).suffix.lower()
        if ext != expected_extension:
            raise UnsafeFileError(
                f"File extension '{ext or 'none'}' does not match "
                f"source type '{expected_extension}'."
            )

    if expected_extension == ".xlsx":
        if not zipfile.is_zipfile(io.BytesIO(payload)):
            raise UnsafeFileError("Invalid Excel .xlsx archive.")
        with zipfile.ZipFile(io.BytesIO(payload)) as zf:
            total_uncompressed = sum(info.file_size for info in zf.infolist())
            if total_uncompressed > MAX_XLSX_UNCOMPRESSED_BYTES:
                raise UnsafeFileError("Excel file exceeds safe uncompressed size limit.")
            names = set(zf.namelist())
            if "xl/workbook.xml" not in names:
                raise UnsafeFileError("Invalid Excel .xlsx workbook structure.")
            if any(name.endswith(".bin") or "vbaproject" in name.lower() for name in names):
                raise UnsafeFileError("Macro-enabled or binary-embedded workbooks are rejected.")
    else:
        try:
            payload.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise UnsafeFileError("Uploaded text file must be valid UTF-8.") from exc

    return safe_name
