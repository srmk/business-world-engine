"""Centralized FastAPI exception handlers producing consistent error envelopes."""

from typing import Any

import structlog
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from starlette.exceptions import HTTPException as StarletteHTTPException

from backend.app.core.exceptions import AppError

logger = structlog.get_logger(__name__)


class ErrorBody(BaseModel):
    """Standardized error payload returned on all failed requests."""

    code: str
    message: str
    details: list[dict[str, Any]] = Field(default_factory=list)
    correlation_id: str | None = None


class ErrorEnvelope(BaseModel):
    """Top-level JSON wrapper for API errors."""

    error: ErrorBody


def _get_correlation_id(request: Request) -> str | None:
    value = getattr(request.state, "correlation_id", None)
    return str(value) if value is not None else None


def _build_error_response(
    status_code: int,
    code: str,
    message: str,
    correlation_id: str | None,
    details: list[dict[str, Any]] | None = None,
) -> JSONResponse:
    envelope = ErrorEnvelope(
        error=ErrorBody(
            code=code,
            message=message,
            details=details or [],
            correlation_id=correlation_id,
        )
    )
    headers = {"X-Correlation-ID": correlation_id} if correlation_id else {}
    return JSONResponse(status_code=status_code, content=envelope.model_dump(), headers=headers)


def register_exception_handlers(app: FastAPI) -> None:
    """Attach centralized exception handlers to the FastAPI application."""

    @app.exception_handler(AppError)
    async def handle_app_error(request: Request, exc: AppError) -> JSONResponse:
        correlation_id = _get_correlation_id(request)
        logger.warning(
            "api.app_error",
            error_code=exc.code,
            status_code=exc.status_code,
            path=request.url.path,
        )
        return _build_error_response(
            status_code=exc.status_code,
            code=exc.code,
            message=exc.message,
            correlation_id=correlation_id,
            details=exc.details,
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        correlation_id = _get_correlation_id(request)
        formatted_details = [
            {
                "loc": [str(part) for part in err.get("loc", ())],
                "message": err.get("msg", "Invalid input"),
                "type": err.get("type", "value_error"),
            }
            for err in exc.errors()
        ]
        logger.info(
            "api.validation_error",
            path=request.url.path,
            error_count=len(formatted_details),
        )
        return _build_error_response(
            status_code=422,
            code="VALIDATION_ERROR",
            message="Request validation failed.",
            correlation_id=correlation_id,
            details=formatted_details,
        )

    @app.exception_handler(StarletteHTTPException)
    async def handle_http_exception(
        request: Request, exc: StarletteHTTPException
    ) -> JSONResponse:
        correlation_id = _get_correlation_id(request)
        code_map = {
            400: "BAD_REQUEST",
            401: "UNAUTHORIZED",
            403: "FORBIDDEN",
            404: "NOT_FOUND",
            405: "METHOD_NOT_ALLOWED",
            409: "CONFLICT",
        }
        error_code = code_map.get(exc.status_code, f"HTTP_{exc.status_code}")
        message = exc.detail if isinstance(exc.detail, str) else "HTTP error"
        return _build_error_response(
            status_code=exc.status_code,
            code=error_code,
            message=message,
            correlation_id=correlation_id,
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_error(request: Request, exc: Exception) -> JSONResponse:
        correlation_id = _get_correlation_id(request)
        logger.exception(
            "api.unhandled_exception",
            path=request.url.path,
            exc_info=exc,
        )
        return _build_error_response(
            status_code=500,
            code="INTERNAL_SERVER_ERROR",
            message="An unexpected internal error occurred.",
            correlation_id=correlation_id,
        )
