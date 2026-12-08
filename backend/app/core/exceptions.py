"""Domain and application exception hierarchy."""

from typing import Any


class AppError(Exception):
    """Base application exception mapped to the standardized API error envelope."""

    def __init__(
        self,
        code: str,
        message: str,
        status_code: int = 400,
        details: list[dict[str, Any]] | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code
        self.details = details or []


class NotFoundError(AppError):
    """Raised when a requested resource does not exist within scope."""

    def __init__(self, message: str = "Resource not found", code: str = "NOT_FOUND") -> None:
        super().__init__(code=code, message=message, status_code=404)


class ValidationAppError(AppError):
    """Raised for domain or input validation failures."""

    def __init__(
        self,
        message: str = "Validation failed",
        details: list[dict[str, Any]] | None = None,
        code: str = "VALIDATION_ERROR",
    ) -> None:
        super().__init__(code=code, message=message, status_code=422, details=details)


class ServiceUnavailableError(AppError):
    """Raised when a required infrastructure dependency is unavailable."""

    def __init__(
        self,
        message: str = "Required dependency is unavailable",
        code: str = "SERVICE_UNAVAILABLE",
        details: list[dict[str, Any]] | None = None,
    ) -> None:
        super().__init__(code=code, message=message, status_code=503, details=details)


class UnauthorizedError(AppError):
    """Raised when authentication credentials are missing, invalid, or revoked."""

    def __init__(
        self,
        message: str = "Authentication required",
        code: str = "UNAUTHORIZED",
    ) -> None:
        super().__init__(code=code, message=message, status_code=401)


class ForbiddenError(AppError):
    """Raised when an authenticated actor lacks required tenant or role permissions."""

    def __init__(
        self,
        message: str = "You do not have permission to perform this action",
        code: str = "FORBIDDEN",
    ) -> None:
        super().__init__(code=code, message=message, status_code=403)


class ConflictError(AppError):
    """Raised when an operation conflicts with existing state or uniqueness rules."""

    def __init__(
        self,
        message: str = "Resource conflict",
        code: str = "CONFLICT",
    ) -> None:
        super().__init__(code=code, message=message, status_code=409)


class AIServiceError(AppError):
    """Raised when Gemini AI invocation, schema validation, or policy checks fail."""

    def __init__(
        self,
        message: str = "AI service failed to produce valid structured output",
        code: str = "AI_SERVICE_ERROR",
        status_code: int = 502,
        details: list[dict[str, Any]] | None = None,
    ) -> None:
        super().__init__(
            code=code, message=message, status_code=status_code, details=details
        )
