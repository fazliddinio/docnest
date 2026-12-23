"""Application exception hierarchy."""

from __future__ import annotations

from typing import Any


class DocNestError(Exception):
    """Base error for domain and infrastructure failures."""

    code: str = "INTERNAL_ERROR"
    status_code: int = 500

    def __init__(
        self,
        message: str,
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.details = details or {}


class ValidationError(DocNestError):
    code = "VALIDATION_ERROR"
    status_code = 422


class NotFoundError(DocNestError):
    code = "NOT_FOUND"
    status_code = 404


class UnauthorizedError(DocNestError):
    code = "UNAUTHORIZED"
    status_code = 401


class ForbiddenError(DocNestError):
    code = "FORBIDDEN"
    status_code = 403


class ConflictError(DocNestError):
    code = "CONFLICT"
    status_code = 409


class RateLimitError(DocNestError):
    code = "RATE_LIMITED"
    status_code = 429


class ServiceUnavailableError(DocNestError):
    code = "SERVICE_UNAVAILABLE"
    status_code = 503


class StorageError(DocNestError):
    code = "STORAGE_ERROR"
    status_code = 500


class ExternalServiceError(DocNestError):
    code = "EXTERNAL_SERVICE_ERROR"
    status_code = 502
