"""Consistent API response and error envelope Pydantic schemas."""

from datetime import UTC, datetime
from typing import Any, Literal

from fastapi import Request
from pydantic import BaseModel, Field


class ResponseMeta(BaseModel):
    """Standard metadata attached to every successful API response."""

    correlation_id: str | None = None
    timestamp: datetime = Field(default_factory=lambda: datetime.now(UTC))


class ApiResponse[T](BaseModel):
    """Standardized top-level success response envelope."""

    success: Literal[True] = True
    data: T
    meta: ResponseMeta


class ErrorBody(BaseModel):
    """Standardized error payload returned on all failed requests."""

    code: str
    message: str
    details: list[dict[str, Any]] = Field(default_factory=list)
    correlation_id: str | None = None


class ErrorEnvelope(BaseModel):
    """Top-level JSON wrapper for API errors."""

    success: Literal[False] = False
    error: ErrorBody


def get_request_correlation_id(request: Request) -> str | None:
    """Extract correlation ID injected by CorrelationIdMiddleware."""
    value = getattr(request.state, "correlation_id", None)
    return str(value) if value is not None else None


def ok_response[T](request: Request, data: T) -> ApiResponse[T]:
    """Wrap any Pydantic payload in the standardized ApiResponse envelope."""
    return ApiResponse(
        data=data,
        meta=ResponseMeta(correlation_id=get_request_correlation_id(request)),
    )
