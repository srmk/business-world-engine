"""Tenant-scoped object storage abstraction for uploaded files and artifacts."""

import hashlib
import uuid
from pathlib import Path

from fastapi import Request

from backend.app.core.config import Settings
from integrations.file_import.safety import sanitize_filename


class LocalObjectStorage:
    """Local filesystem storage scoped strictly by tenant_id (swappable for S3/MinIO)."""

    def __init__(self, root_dir: str) -> None:
        self.root = Path(root_dir).resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def _safe_resolve(self, storage_key: str) -> Path:
        candidate = (self.root / storage_key).resolve()
        if self.root != candidate and self.root not in candidate.parents:
            raise ValueError("Invalid storage key path traversal attempt.")
        return candidate

    def put_import_file(
        self,
        tenant_id: uuid.UUID,
        sync_run_id: uuid.UUID,
        filename: str,
        payload: bytes,
    ) -> tuple[str, str]:
        """Store uploaded import bytes under tenant-scoped directory and return (key, sha256)."""
        safe_name = sanitize_filename(filename)
        storage_key = f"tenants/{tenant_id}/imports/{sync_run_id}/{safe_name}"
        target = self._safe_resolve(storage_key)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(payload)
        digest = hashlib.sha256(payload).hexdigest()
        return storage_key, digest

    def put_report_artifact(
        self,
        tenant_id: uuid.UUID,
        report_id: uuid.UUID,
        filename: str,
        payload: bytes,
    ) -> tuple[str, str]:
        """Store exported report artifact bytes under tenant-scoped directory."""
        safe_name = sanitize_filename(filename)
        storage_key = f"tenants/{tenant_id}/reports/{report_id}/{safe_name}"
        target = self._safe_resolve(storage_key)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(payload)
        digest = hashlib.sha256(payload).hexdigest()
        return storage_key, digest

    def read_bytes(self, tenant_id: uuid.UUID, storage_key: str) -> bytes:
        """Read bytes only if storage_key belongs to the authorized tenant prefix."""
        expected_prefix = f"tenants/{tenant_id}/"
        if not storage_key.startswith(expected_prefix):
            raise PermissionError("Storage key does not belong to active tenant.")
        target = self._safe_resolve(storage_key)
        return target.read_bytes()


def get_object_storage(request: Request) -> LocalObjectStorage:
    """Resolve application-scoped object storage."""
    settings: Settings = request.app.state.settings
    return LocalObjectStorage(settings.object_storage_dir)
