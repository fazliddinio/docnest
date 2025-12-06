"""Enhanced error handling utilities."""

from typing import Any
import structlog

logger = structlog.get_logger()


class AppError(Exception):
    """Base application error."""
    
    def __init__(
        self,
        message: str,
        code: str = "APPLICATION_ERROR",
        status_code: int = 500,
        details: dict[str, Any] | None = None,
    ):
        """Initialize application error.
        
        Args:
            message: Error message.
            code: Error code.
            status_code: HTTP status code.
            details: Additional error details.
        """
        self.message = message
        self.code = code
        self.status_code = status_code
        self.details = details or {}
        super().__init__(self.message)


class ValidationError(AppError):
    """Validation error."""
    
    def __init__(self, message: str, details: dict[str, Any] | None = None):
        super().__init__(
            message=message,
            code="VALIDATION_ERROR",
            status_code=400,
            details=details,
        )


class NotFoundError(AppError):
    """Resource not found error."""
    
    def __init__(self, resource: str = "Resource"):
        super().__init__(
            message=f"{resource} not found",
            code="NOT_FOUND",
            status_code=404,
        )


class UnauthorizedError(AppError):
    """Unauthorized access error."""
    
    def __init__(self, message: str = "Unauthorized"):
        super().__init__(
            message=message,
            code="UNAUTHORIZED",
            status_code=401,
        )


class ForbiddenError(AppError):
    """Forbidden access error."""
    
    def __init__(self, message: str = "Forbidden"):
        super().__init__(
            message=message,
            code="FORBIDDEN",
            status_code=403,
        )


class RateLimitError(AppError):
    """Rate limit exceeded error."""
    
    def __init__(self, message: str = "Rate limit exceeded", retry_after: int = 60):
        super().__init__(
            message=message,
            code="RATE_LIMITED",
            status_code=429,
            details={"retry_after": retry_after},
        )


class ServiceUnavailableError(AppError):
    """Service unavailable error."""
    
    def __init__(self, service: str, message: str | None = None):
        super().__init__(
            message=message or f"{service} service is unavailable",
            code="SERVICE_UNAVAILABLE",
            status_code=503,
            details={"service": service},
        )


def handle_error(error: Exception, context: dict[str, Any] | None = None) -> dict[str, Any]:
    """Handle and format error for API response.
    
    Args:
        error: The exception to handle.
        context: Additional context for logging.
        
    Returns:
        Formatted error response.
    """
    if isinstance(error, AppError):
        logger.warning(
            "Application error",
            error_code=error.code,
            message=error.message,
            details=error.details,
            context=context,
        )
        return {
            "code": error.code,
            "message": error.message,
            "details": error.details,
        }
    else:
        logger.error(
            "Unexpected error",
            error_type=type(error).__name__,
            error=str(error),
            context=context,
            exc_info=True,
        )
        return {
            "code": "INTERNAL_ERROR",
            "message": "An unexpected error occurred",
            "details": None,
        }

