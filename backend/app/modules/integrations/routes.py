"""HTTP endpoints for Integration Center sources, uploads, mappings, syncs, and quality."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, File, UploadFile, status
from sqlalchemy.orm import Session

from backend.app.core.exceptions import ValidationAppError
from backend.app.infrastructure.db.session import get_db_session
from backend.app.infrastructure.storage.local import LocalObjectStorage, get_object_storage
from backend.app.modules.canonical_data.schemas import DataQualityReportResponse
from backend.app.modules.identity.dependencies import RequestAuthContext, require_permission
from backend.app.modules.integrations.schemas import (
    ConnectionTestResponse,
    FieldMappingResponse,
    FieldMappingUpsertRequest,
    ImportExecuteRequest,
    IntegrationCreateRequest,
    IntegrationResponse,
    SyncRunDetailResponse,
    SyncRunResponse,
    UploadPreviewResponse,
)
from backend.app.modules.integrations.services import IntegrationService
from integrations.file_import.safety import MAX_UPLOAD_BYTES

router = APIRouter(prefix="/integrations", tags=["integrations"])


@router.get("", response_model=list[IntegrationResponse], summary="List integration sources")
def list_integrations(
    auth: Annotated[RequestAuthContext, Depends(require_permission("integrations:read"))],
    db: Annotated[Session, Depends(get_db_session)],
    storage: Annotated[LocalObjectStorage, Depends(get_object_storage)],
) -> list[IntegrationResponse]:
    return IntegrationService(db, storage).list_connections(auth)


@router.post(
    "",
    response_model=IntegrationResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register an integration source",
)
def create_integration(
    payload: IntegrationCreateRequest,
    auth: Annotated[RequestAuthContext, Depends(require_permission("integrations:write"))],
    db: Annotated[Session, Depends(get_db_session)],
    storage: Annotated[LocalObjectStorage, Depends(get_object_storage)],
) -> IntegrationResponse:
    return IntegrationService(db, storage).create_connection(auth, payload)


@router.post(
    "/{connection_id}/test",
    response_model=ConnectionTestResponse,
    summary="Test integration source health",
)
def test_integration(
    connection_id: uuid.UUID,
    auth: Annotated[RequestAuthContext, Depends(require_permission("integrations:write"))],
    db: Annotated[Session, Depends(get_db_session)],
    storage: Annotated[LocalObjectStorage, Depends(get_object_storage)],
) -> ConnectionTestResponse:
    return IntegrationService(db, storage).test_connection(auth, connection_id)


@router.post(
    "/{connection_id}/upload",
    response_model=UploadPreviewResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Upload CSV, Excel, or JSON file and preview detected fields",
)
async def upload_integration_file(
    connection_id: uuid.UUID,
    file: Annotated[UploadFile, File(...)],
    auth: Annotated[RequestAuthContext, Depends(require_permission("integrations:write"))],
    db: Annotated[Session, Depends(get_db_session)],
    storage: Annotated[LocalObjectStorage, Depends(get_object_storage)],
) -> UploadPreviewResponse:
    chunks: list[bytes] = []
    total_bytes = 0
    chunk_size = 64 * 1024
    while True:
        chunk = await file.read(chunk_size)
        if not chunk:
            break
        total_bytes += len(chunk)
        if total_bytes > MAX_UPLOAD_BYTES:
            raise ValidationAppError(
                f"Uploaded file exceeds maximum allowed size of "
                f"{MAX_UPLOAD_BYTES // (1024 * 1024)} MB."
            )
        chunks.append(chunk)
    content = b"".join(chunks)
    return IntegrationService(db, storage).upload_file(
        auth=auth,
        connection_id=connection_id,
        filename=file.filename or "upload.dat",
        payload=content,
    )


@router.get(
    "/{connection_id}/mappings",
    response_model=list[FieldMappingResponse],
    summary="List field mapping versions for a connection",
)
def list_mappings(
    connection_id: uuid.UUID,
    auth: Annotated[RequestAuthContext, Depends(require_permission("integrations:read"))],
    db: Annotated[Session, Depends(get_db_session)],
    storage: Annotated[LocalObjectStorage, Depends(get_object_storage)],
) -> list[FieldMappingResponse]:
    return IntegrationService(db, storage).get_mappings(auth, connection_id)


@router.put(
    "/{connection_id}/mappings",
    response_model=FieldMappingResponse,
    summary="Validate and save a new field mapping version",
)
def save_mapping(
    connection_id: uuid.UUID,
    payload: FieldMappingUpsertRequest,
    auth: Annotated[RequestAuthContext, Depends(require_permission("integrations:write"))],
    db: Annotated[Session, Depends(get_db_session)],
    storage: Annotated[LocalObjectStorage, Depends(get_object_storage)],
) -> FieldMappingResponse:
    return IntegrationService(db, storage).save_mapping(auth, connection_id, payload)


@router.post(
    "/{connection_id}/imports",
    response_model=SyncRunDetailResponse,
    summary="Execute import mapping and canonical persistence for an uploaded file",
)
def execute_import(
    connection_id: uuid.UUID,
    payload: ImportExecuteRequest,
    auth: Annotated[RequestAuthContext, Depends(require_permission("integrations:write"))],
    db: Annotated[Session, Depends(get_db_session)],
    storage: Annotated[LocalObjectStorage, Depends(get_object_storage)],
) -> SyncRunDetailResponse:
    return IntegrationService(db, storage).execute_import(auth, connection_id, payload)


@router.get(
    "/{connection_id}/sync-runs",
    response_model=list[SyncRunResponse],
    summary="List import sync history for an integration",
)
def list_sync_runs(
    connection_id: uuid.UUID,
    auth: Annotated[RequestAuthContext, Depends(require_permission("integrations:read"))],
    db: Annotated[Session, Depends(get_db_session)],
    storage: Annotated[LocalObjectStorage, Depends(get_object_storage)],
) -> list[SyncRunResponse]:
    return IntegrationService(db, storage).list_sync_runs(auth, connection_id)


@router.get(
    "/sync-runs/{sync_run_id}",
    response_model=SyncRunDetailResponse,
    summary="Inspect sync run details and row rejection errors",
)
def get_sync_run_detail(
    sync_run_id: uuid.UUID,
    auth: Annotated[RequestAuthContext, Depends(require_permission("integrations:read"))],
    db: Annotated[Session, Depends(get_db_session)],
    storage: Annotated[LocalObjectStorage, Depends(get_object_storage)],
) -> SyncRunDetailResponse:
    return IntegrationService(db, storage).get_sync_run_detail(auth, sync_run_id)


@router.get(
    "/{connection_id}/data-quality",
    response_model=DataQualityReportResponse,
    summary="Inspect connection health and data quality metrics",
)
def get_connection_data_quality(
    connection_id: uuid.UUID,
    auth: Annotated[RequestAuthContext, Depends(require_permission("integrations:read"))],
    db: Annotated[Session, Depends(get_db_session)],
    storage: Annotated[LocalObjectStorage, Depends(get_object_storage)],
) -> DataQualityReportResponse:
    return IntegrationService(db, storage).get_connection_data_quality(auth, connection_id)
