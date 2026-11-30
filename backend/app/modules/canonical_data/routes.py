"""HTTP endpoints for canonical schemas, data quality, and immutable snapshots."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from backend.app.infrastructure.db.session import get_db_session
from backend.app.modules.canonical_data.schemas import (
    CanonicalDomainSchemaResponse,
    CanonicalSummaryResponse,
    DataQualityReportResponse,
    SnapshotCreateRequest,
    SnapshotResponse,
)
from backend.app.modules.canonical_data.services import CanonicalDataService
from backend.app.modules.identity.dependencies import RequestAuthContext, require_permission

router = APIRouter(tags=["canonical-data-and-snapshots"])


@router.get(
    "/canonical/schemas",
    response_model=list[CanonicalDomainSchemaResponse],
    summary="List canonical retail entity target schemas",
)
def list_canonical_schemas(
    _auth: Annotated[RequestAuthContext, Depends(require_permission("canonical_data:read"))],
    db: Annotated[Session, Depends(get_db_session)],
) -> list[CanonicalDomainSchemaResponse]:
    return CanonicalDataService(db).list_domain_schemas()


@router.get(
    "/canonical/data-quality",
    response_model=DataQualityReportResponse,
    summary="Evaluate tenant canonical data quality and temporal consistency",
)
def get_tenant_data_quality(
    auth: Annotated[RequestAuthContext, Depends(require_permission("canonical_data:read"))],
    db: Annotated[Session, Depends(get_db_session)],
) -> DataQualityReportResponse:
    return CanonicalDataService(db).get_data_quality(auth)


@router.get(
    "/canonical/summary",
    response_model=CanonicalSummaryResponse,
    summary="Get canonical entity record counts",
)
def get_canonical_summary(
    auth: Annotated[RequestAuthContext, Depends(require_permission("canonical_data:read"))],
    db: Annotated[Session, Depends(get_db_session)],
) -> CanonicalSummaryResponse:
    return CanonicalDataService(db).get_summary(auth)


@router.get(
    "/snapshots",
    response_model=list[SnapshotResponse],
    summary="List immutable Digital Twin snapshots",
)
def list_snapshots(
    auth: Annotated[RequestAuthContext, Depends(require_permission("canonical_data:read"))],
    db: Annotated[Session, Depends(get_db_session)],
) -> list[SnapshotResponse]:
    return CanonicalDataService(db).list_snapshots(auth)


@router.post(
    "/snapshots",
    response_model=SnapshotResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create an immutable Digital Twin snapshot",
)
def create_snapshot(
    payload: SnapshotCreateRequest,
    auth: Annotated[RequestAuthContext, Depends(require_permission("snapshots:write"))],
    db: Annotated[Session, Depends(get_db_session)],
) -> SnapshotResponse:
    return CanonicalDataService(db).create_snapshot(auth, payload)


@router.get(
    "/snapshots/{snapshot_id}",
    response_model=SnapshotResponse,
    summary="Inspect an immutable Digital Twin snapshot",
)
def get_snapshot(
    snapshot_id: uuid.UUID,
    auth: Annotated[RequestAuthContext, Depends(require_permission("canonical_data:read"))],
    db: Annotated[Session, Depends(get_db_session)],
) -> SnapshotResponse:
    return CanonicalDataService(db).get_snapshot(auth, snapshot_id)
