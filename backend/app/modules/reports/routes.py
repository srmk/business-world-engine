"""HTTP endpoints for BI dashboard, 11-section simulation reports, and exports."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from backend.app.infrastructure.db.session import get_db_session
from backend.app.infrastructure.storage.local import LocalObjectStorage, get_object_storage
from backend.app.modules.identity.dependencies import RequestAuthContext, require_permission
from backend.app.modules.reports.schemas import (
    BIDashboardResponse,
    ReportArtifactResponse,
    ReportCreateRequest,
    ReportDetailResponse,
    ReportExportRequest,
    ReportSummaryResponse,
)
from backend.app.modules.reports.services import ReportsService

router = APIRouter(prefix="/reports", tags=["reports"])


@router.get(
    "/dashboard",
    response_model=BIDashboardResponse,
    summary="Get executive and operational BI dashboard metrics",
)
def get_dashboard(
    auth: Annotated[RequestAuthContext, Depends(require_permission("reports:read"))],
    db: Annotated[Session, Depends(get_db_session)],
) -> BIDashboardResponse:
    return ReportsService(db).get_dashboard(auth)


@router.get("", response_model=list[ReportSummaryResponse], summary="List verification reports")
def list_reports(
    auth: Annotated[RequestAuthContext, Depends(require_permission("reports:read"))],
    db: Annotated[Session, Depends(get_db_session)],
) -> list[ReportSummaryResponse]:
    return ReportsService(db).list_reports(auth)


@router.post(
    "",
    response_model=ReportDetailResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Generate an immutable 11-section report from stored simulation evidence",
)
def generate_report(
    payload: ReportCreateRequest,
    auth: Annotated[RequestAuthContext, Depends(require_permission("reports:write"))],
    db: Annotated[Session, Depends(get_db_session)],
) -> ReportDetailResponse:
    return ReportsService(db).generate_report(auth, payload)


@router.get(
    "/{report_id}",
    response_model=ReportDetailResponse,
    summary="Get full 11-section report detail and export artifacts",
)
def get_report_detail(
    report_id: uuid.UUID,
    auth: Annotated[RequestAuthContext, Depends(require_permission("reports:read"))],
    db: Annotated[Session, Depends(get_db_session)],
) -> ReportDetailResponse:
    return ReportsService(db).get_report_detail(auth, report_id)


@router.post(
    "/{report_id}/exports",
    response_model=ReportArtifactResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Export a report to PDF or CSV",
)
def export_report(
    report_id: uuid.UUID,
    payload: ReportExportRequest,
    auth: Annotated[RequestAuthContext, Depends(require_permission("reports:export"))],
    db: Annotated[Session, Depends(get_db_session)],
    storage: Annotated[LocalObjectStorage, Depends(get_object_storage)],
) -> ReportArtifactResponse:
    return ReportsService(db, storage=storage).export_report(auth, report_id, payload)


@router.get(
    "/{report_id}/artifacts/{artifact_id}/download",
    summary="Download a tenant-scoped PDF or CSV report artifact",
)
def download_report_artifact(
    report_id: uuid.UUID,
    artifact_id: uuid.UUID,
    auth: Annotated[RequestAuthContext, Depends(require_permission("reports:export"))],
    db: Annotated[Session, Depends(get_db_session)],
    storage: Annotated[LocalObjectStorage, Depends(get_object_storage)],
) -> Response:
    artifact, raw_bytes = ReportsService(db, storage=storage).download_artifact(
        auth, report_id, artifact_id
    )
    return Response(
        content=raw_bytes,
        media_type=artifact.content_type,
        headers={
            "Content-Disposition": f'attachment; filename="{artifact.filename}"',
            "X-Content-Type-Options": "nosniff",
        },
    )
