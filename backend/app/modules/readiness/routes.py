"""HTTP endpoints for deterministic READY / BLOCKED / INCONCLUSIVE launch readiness."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from backend.app.infrastructure.db.session import get_db_session
from backend.app.modules.identity.dependencies import RequestAuthContext, require_permission
from backend.app.modules.readiness.schemas import (
    ReadinessAssessmentResponse,
    ReadinessEvaluateRequest,
)
from backend.app.modules.readiness.service import ReadinessService

router = APIRouter(prefix="/readiness", tags=["readiness"])


@router.get(
    "",
    response_model=list[ReadinessAssessmentResponse],
    summary="List deterministic launch readiness assessments",
)
def list_readiness_assessments(
    auth: Annotated[RequestAuthContext, Depends(require_permission("readiness:read"))],
    db: Annotated[Session, Depends(get_db_session)],
) -> list[ReadinessAssessmentResponse]:
    return ReadinessService(db).list_assessments(auth)


@router.post(
    "/evaluate",
    response_model=ReadinessAssessmentResponse,
    summary="Evaluate deterministic READY / BLOCKED / INCONCLUSIVE launch readiness",
)
def evaluate_readiness(
    payload: ReadinessEvaluateRequest,
    auth: Annotated[RequestAuthContext, Depends(require_permission("readiness:evaluate"))],
    db: Annotated[Session, Depends(get_db_session)],
) -> ReadinessAssessmentResponse:
    return ReadinessService(db).evaluate(auth, payload)


@router.get(
    "/{assessment_id}",
    response_model=ReadinessAssessmentResponse,
    summary="Get deterministic readiness assessment details",
)
def get_readiness_assessment(
    assessment_id: uuid.UUID,
    auth: Annotated[RequestAuthContext, Depends(require_permission("readiness:read"))],
    db: Annotated[Session, Depends(get_db_session)],
) -> ReadinessAssessmentResponse:
    return ReadinessService(db).get_assessment(auth, assessment_id)
