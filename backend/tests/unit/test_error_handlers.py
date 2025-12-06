"""Unit tests for error handlers."""

import pytest
from app.core.error_handlers import (
    AppError,
    ValidationError,
    NotFoundError,
    UnauthorizedError,
    ForbiddenError,
    RateLimitError,
    ServiceUnavailableError,
    handle_error,
)


def test_app_error_creation():
    """Test AppError creation."""
    error = AppError("Test error", code="TEST_ERROR", status_code=400)
    assert error.message == "Test error"
    assert error.code == "TEST_ERROR"
    assert error.status_code == 400


def test_validation_error():
    """Test ValidationError."""
    error = ValidationError("Invalid input", details={"field": "email"})
    assert error.status_code == 400
    assert error.code == "VALIDATION_ERROR"
    assert "field" in error.details


def test_not_found_error():
    """Test NotFoundError."""
    error = NotFoundError("User")
    assert error.status_code == 404
    assert error.code == "NOT_FOUND"
    assert "User" in error.message


def test_unauthorized_error():
    """Test UnauthorizedError."""
    error = UnauthorizedError("Invalid token")
    assert error.status_code == 401
    assert error.code == "UNAUTHORIZED"


def test_forbidden_error():
    """Test ForbiddenError."""
    error = ForbiddenError("Insufficient permissions")
    assert error.status_code == 403
    assert error.code == "FORBIDDEN"


def test_rate_limit_error():
    """Test RateLimitError."""
    error = RateLimitError("Too many requests", retry_after=60)
    assert error.status_code == 429
    assert error.code == "RATE_LIMITED"
    assert error.details["retry_after"] == 60


def test_service_unavailable_error():
    """Test ServiceUnavailableError."""
    error = ServiceUnavailableError("Redis", "Service down")
    assert error.status_code == 503
    assert error.code == "SERVICE_UNAVAILABLE"
    assert error.details["service"] == "Redis"


def test_handle_error_app_error():
    """Test handle_error with AppError."""
    error = ValidationError("Invalid input")
    result = handle_error(error)
    
    assert result["code"] == "VALIDATION_ERROR"
    assert result["message"] == "Invalid input"


def test_handle_error_generic_exception():
    """Test handle_error with generic exception."""
    error = ValueError("Unexpected error")
    result = handle_error(error)
    
    assert result["code"] == "INTERNAL_ERROR"
    assert "unexpected error" in result["message"].lower()

