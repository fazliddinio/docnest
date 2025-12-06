"""Organization schemas."""

from datetime import datetime
from uuid import UUID

from pydantic import Field, field_validator
import re

from app.models.organization import OrgRole
from app.schemas.common import BaseSchema, TimestampSchema


class OrganizationCreate(BaseSchema):
    """Schema for creating an organization."""

    name: str = Field(..., min_length=1, max_length=255)
    slug: str | None = Field(default=None, max_length=100)

    @field_validator("slug")
    @classmethod
    def validate_slug(cls, v: str | None) -> str | None:
        """Validate slug format."""
        if v is None:
            return v
        if not re.match(r"^[a-z0-9]+(?:-[a-z0-9]+)*$", v):
            raise ValueError("Slug must be lowercase alphanumeric with hyphens")
        return v


class OrganizationUpdate(BaseSchema):
    """Schema for updating an organization."""

    name: str | None = Field(default=None, min_length=1, max_length=255)
    settings: dict | None = None


class OrganizationStats(BaseSchema):
    """Organization statistics."""
    
    document_count: int
    storage_used_bytes: int
    member_count: int
    recent_documents: int  # uploaded in last 30 days


class OrganizationResponse(TimestampSchema):
    """Organization response schema."""

    id: UUID
    name: str
    slug: str
    settings: dict = {}


class OrganizationWithRole(OrganizationResponse):
    """Organization with user's role."""

    role: OrgRole
    member_count: int | None = None
    document_count: int | None = None


class MemberResponse(BaseSchema):
    """Organization member response."""

    user_id: UUID
    email: str
    name: str | None
    role: OrgRole
    joined_at: datetime
    invited_by: str | None = None


class MemberInvite(BaseSchema):
    """Schema for inviting a member."""

    email: str = Field(..., min_length=5, max_length=255)
    role: OrgRole = Field(default=OrgRole.MEMBER)

    @field_validator("role")
    @classmethod
    def validate_role(cls, v: OrgRole) -> OrgRole:
        """Cannot invite as owner."""
        if v == OrgRole.OWNER:
            raise ValueError("Cannot invite user as owner")
        return v


class InvitationResponse(BaseSchema):
    """Member invitation response."""

    invitation_id: UUID
    email: str
    role: OrgRole
    invited_by: str
    expires_at: datetime


class RoleUpdate(BaseSchema):
    """Schema for updating member role."""

    role: OrgRole

    @field_validator("role")
    @classmethod
    def validate_role(cls, v: OrgRole) -> OrgRole:
        """Cannot set role to owner via update."""
        if v == OrgRole.OWNER:
            raise ValueError("Cannot set role to owner, use ownership transfer")
        return v


class RoleUpdateResponse(BaseSchema):
    """Role update response."""

    user_id: UUID
    role: OrgRole
    updated_at: datetime


class UsageMetric(BaseSchema):
    """Individual usage metric."""
    
    current: int | float
    limit: int | float
    percentage: float


class UsageCosts(BaseSchema):
    """API usage costs."""
    
    embedding_tokens: int
    llm_tokens_in: int
    llm_tokens_out: int
    estimated_api_cost_usd: float


class PlanLimits(BaseSchema):
    """Plan limits."""
    
    max_documents: int
    max_storage_gb: int
    max_rag_queries_per_month: int


class PlanInfo(BaseSchema):
    """Plan information."""
    
    name: str
    limits: PlanLimits


class UsagePeriod(BaseSchema):
    """Usage period dates."""
    
    start: datetime
    end: datetime


class UsageDetails(BaseSchema):
    """Detailed usage metrics."""
    
    documents: UsageMetric
    storage_gb: UsageMetric
    rag_queries: UsageMetric


class CurrentUsageResponse(BaseSchema):
    """Current usage response per spec."""
    
    period: UsagePeriod
    plan: PlanInfo
    usage: UsageDetails
    costs: UsageCosts

