"""Authentication schemas."""

import re
from uuid import UUID

from pydantic import EmailStr, Field, field_validator

from app.schemas.common import BaseSchema, TimestampSchema


class UserBase(BaseSchema):
    """Base user schema."""

    email: EmailStr
    name: str | None = None


class UserCreate(UserBase):
    """Schema for user registration."""

    password: str = Field(..., min_length=12)
    organization_name: str = Field(..., min_length=1, max_length=255)

    @field_validator("password")
    @classmethod
    def validate_password_strength(cls, v: str) -> str:
        """Validate password meets security requirements."""
        errors = []
        
        if not any(c.isupper() for c in v):
            errors.append("uppercase letter")
        if not any(c.islower() for c in v):
            errors.append("lowercase letter")
        if not any(c.isdigit() for c in v):
            errors.append("number")
        if not re.search(r"[!@#$%^&*()_+\-=\[\]{}|;':\",./<>?]", v):
            errors.append("special character")
        
        if errors:
            raise ValueError(f"Password must contain: {', '.join(errors)}")
        
        return v


class UserLogin(BaseSchema):
    """Schema for user login."""

    email: EmailStr
    password: str


class UserResponse(UserBase, TimestampSchema):
    """User response schema."""

    id: UUID
    is_active: bool
    email_verified: bool


class TokenResponse(BaseSchema):
    """JWT token response."""

    access_token: str
    refresh_token: str
    expires_in: int


class TokenRefreshRequest(BaseSchema):
    """Token refresh request."""

    refresh_token: str


class TokenRefreshResponse(BaseSchema):
    """Token refresh response."""

    access_token: str
    expires_in: int


class OrganizationBasic(BaseSchema):
    """Basic organization info for auth response."""

    id: UUID
    name: str
    slug: str
    role: str


class AuthResponse(BaseSchema):
    """Authentication response with user and tokens."""

    user: UserResponse
    organization: OrganizationBasic
    tokens: TokenResponse


class LoginResponse(BaseSchema):
    """Login response with user and tokens."""

    user: UserResponse
    tokens: TokenResponse


class MeResponse(BaseSchema):
    """Current user info response."""

    user: UserResponse
    organizations: list[OrganizationBasic]


class UserUpdate(BaseSchema):
    """Schema for updating user profile."""

    name: str = Field(..., min_length=2, max_length=100)


class PasswordChange(BaseSchema):
    """Schema for password change."""

    current_password: str
    new_password: str = Field(..., min_length=12)

    @field_validator("new_password")
    @classmethod
    def validate_password_strength(cls, v: str) -> str:
        """Validate password meets security requirements."""
        return UserCreate.validate_password_strength(v)
