"""HTTP endpoints for business configurations, immutable versioning, and diffing."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from backend.app.infrastructure.db.session import get_db_session
from backend.app.modules.configurations.schemas import (
    BusinessConfigurationCreateRequest,
    BusinessConfigurationDetailResponse,
    BusinessConfigurationResponse,
    BusinessConfigurationVersionResponse,
    ConfigurationCompareResponse,
    ConfigurationPublishRequest,
    ConfigurationVersionCreateRequest,
    ConfigurationVersionUpdateRequest,
)
from backend.app.modules.configurations.services import ConfigurationService
from backend.app.modules.identity.dependencies import RequestAuthContext, require_permission

router = APIRouter(prefix="/business-configurations", tags=["business-configurations"])


@router.get(
    "",
    response_model=list[BusinessConfigurationResponse],
    summary="List business configurations",
)
def list_configurations(
    auth: Annotated[RequestAuthContext, Depends(require_permission("configurations:read"))],
    db: Annotated[Session, Depends(get_db_session)],
) -> list[BusinessConfigurationResponse]:
    return ConfigurationService(db).list_configurations(auth)


@router.post(
    "",
    response_model=BusinessConfigurationDetailResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create business configuration with initial draft version",
)
def create_configuration(
    payload: BusinessConfigurationCreateRequest,
    auth: Annotated[RequestAuthContext, Depends(require_permission("configurations:write"))],
    db: Annotated[Session, Depends(get_db_session)],
) -> BusinessConfigurationDetailResponse:
    return ConfigurationService(db).create_configuration(auth, payload)


@router.get(
    "/{configuration_id}",
    response_model=BusinessConfigurationDetailResponse,
    summary="Get configuration and version history",
)
def get_configuration(
    configuration_id: uuid.UUID,
    auth: Annotated[RequestAuthContext, Depends(require_permission("configurations:read"))],
    db: Annotated[Session, Depends(get_db_session)],
) -> BusinessConfigurationDetailResponse:
    return ConfigurationService(db).get_configuration_detail(auth, configuration_id)


@router.post(
    "/{configuration_id}/versions",
    response_model=BusinessConfigurationVersionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new draft configuration version",
)
def create_configuration_version(
    configuration_id: uuid.UUID,
    payload: ConfigurationVersionCreateRequest,
    auth: Annotated[RequestAuthContext, Depends(require_permission("configurations:write"))],
    db: Annotated[Session, Depends(get_db_session)],
) -> BusinessConfigurationVersionResponse:
    return ConfigurationService(db).create_version(auth, configuration_id, payload)


@router.put(
    "/{configuration_id}/versions/{version_id}",
    response_model=BusinessConfigurationVersionResponse,
    summary="Update a draft configuration version (published versions are immutable)",
)
def update_configuration_draft(
    configuration_id: uuid.UUID,
    version_id: uuid.UUID,
    payload: ConfigurationVersionUpdateRequest,
    auth: Annotated[RequestAuthContext, Depends(require_permission("configurations:write"))],
    db: Annotated[Session, Depends(get_db_session)],
) -> BusinessConfigurationVersionResponse:
    return ConfigurationService(db).update_draft_version(
        auth, configuration_id, version_id, payload
    )


@router.post(
    "/{configuration_id}/publish",
    response_model=BusinessConfigurationVersionResponse,
    summary="Publish a draft configuration version as immutable",
)
def publish_configuration(
    configuration_id: uuid.UUID,
    auth: Annotated[RequestAuthContext, Depends(require_permission("configurations:publish"))],
    db: Annotated[Session, Depends(get_db_session)],
    payload: ConfigurationPublishRequest | None = None,
) -> BusinessConfigurationVersionResponse:
    return ConfigurationService(db).publish_version(
        auth, configuration_id, payload or ConfigurationPublishRequest()
    )


@router.post(
    "/{configuration_id}/versions/{version_id}/publish",
    response_model=BusinessConfigurationVersionResponse,
    summary="Publish a specific draft configuration version as immutable",
)
def publish_specific_version(
    configuration_id: uuid.UUID,
    version_id: uuid.UUID,
    auth: Annotated[RequestAuthContext, Depends(require_permission("configurations:publish"))],
    db: Annotated[Session, Depends(get_db_session)],
    payload: ConfigurationPublishRequest | None = None,
) -> BusinessConfigurationVersionResponse:
    return ConfigurationService(db).publish_version(
        auth,
        configuration_id,
        payload or ConfigurationPublishRequest(),
        explicit_version_id=version_id,
    )


@router.get(
    "/{configuration_id}/compare",
    response_model=ConfigurationCompareResponse,
    summary="Compare two configuration versions field-by-field",
)
def compare_configuration_versions(
    configuration_id: uuid.UUID,
    from_version: Annotated[int, Query(ge=1)],
    to_version: Annotated[int, Query(ge=1)],
    auth: Annotated[RequestAuthContext, Depends(require_permission("configurations:read"))],
    db: Annotated[Session, Depends(get_db_session)],
) -> ConfigurationCompareResponse:
    return ConfigurationService(db).compare_versions(
        auth, configuration_id, from_version, to_version
    )
