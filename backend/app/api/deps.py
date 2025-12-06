"""API dependencies for authentication and authorization."""

from datetime import datetime, timezone
from typing import Annotated
from uuid import UUID

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.database import get_db
from app.core.security import decode_token
from app.models.organization import Organization, OrganizationMembership, OrgRole
from app.models.user import User


# Bearer token security scheme
bearer_scheme = HTTPBearer(auto_error=False)


class AuthenticationError(HTTPException):
    """Authentication failure exception."""

    def __init__(self, message: str = "Could not validate credentials"):
        super().__init__(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "UNAUTHORIZED", "message": message},
            headers={"WWW-Authenticate": "Bearer"},
        )


class AuthorizationError(HTTPException):
    """Authorization failure exception."""

    def __init__(self, message: str = "Insufficient permissions"):
        super().__init__(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "FORBIDDEN", "message": message},
        )


class NotFoundError(HTTPException):
    """Resource not found exception."""

    def __init__(self, resource: str = "Resource"):
        super().__init__(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "NOT_FOUND", "message": f"{resource} not found"},
        )


async def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> User:
    """Get current authenticated user from JWT token.
    
    Args:
        credentials: Bearer token from Authorization header.
        db: Database session.
        
    Returns:
        The authenticated user.
        
    Raises:
        AuthenticationError: If token is invalid or user not found.
    """
    if not credentials:
        raise AuthenticationError("Missing authentication token")
    
    payload = decode_token(credentials.credentials)
    if not payload:
        raise AuthenticationError("Invalid or expired token")
    
    # Verify token type
    if payload.get("type") != "access":
        raise AuthenticationError("Invalid token type")
    
    # Get user ID from token
    user_id = payload.get("sub")
    if not user_id:
        raise AuthenticationError("Invalid token payload")
    
    # Load user from database
    try:
        user_uuid = UUID(user_id)
    except ValueError:
        raise AuthenticationError("Invalid user ID in token")
    
    result = await db.execute(
        select(User)
        .where(User.id == user_uuid)
        .where(User.deleted_at.is_(None))
    )
    user = result.scalar_one_or_none()
    
    if not user:
        raise AuthenticationError("User not found")
    
    if not user.is_active:
        raise AuthenticationError("User account is disabled")
    
    return user


# Type alias for dependency injection
CurrentUser = Annotated[User, Depends(get_current_user)]


async def get_current_user_with_orgs(
    user: CurrentUser,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> User:
    """Get current user with organizations loaded.
    
    Args:
        user: Current authenticated user.
        db: Database session.
        
    Returns:
        User with memberships relationship loaded.
    """
    result = await db.execute(
        select(User)
        .options(selectinload(User.memberships).selectinload(OrganizationMembership.organization))
        .where(User.id == user.id)
    )
    return result.scalar_one()


CurrentUserWithOrgs = Annotated[User, Depends(get_current_user_with_orgs)]


class OrgMembershipChecker:
    """Dependency class for checking organization membership and role."""

    def __init__(self, required_role: OrgRole | None = None):
        """Initialize with required minimum role.
        
        Args:
            required_role: Minimum role required for access.
                None = any membership
                VIEWER = viewer or higher
                MEMBER = member or higher
                ADMIN = admin or higher
                OWNER = owner only
        """
        self.required_role = required_role
        self._role_hierarchy = {
            OrgRole.VIEWER: 1,
            OrgRole.MEMBER: 2,
            OrgRole.ADMIN: 3,
            OrgRole.OWNER: 4,
        }

    async def __call__(
        self,
        org_id: UUID,
        user: CurrentUser,
        db: Annotated[AsyncSession, Depends(get_db)],
    ) -> OrganizationMembership:
        """Check if user is a member of the organization with required role.
        
        Args:
            org_id: Organization ID from path.
            user: Current authenticated user.
            db: Database session.
            
        Returns:
            The user's membership record.
            
        Raises:
            NotFoundError: If organization doesn't exist.
            AuthorizationError: If user doesn't have required role.
        """
        # Check organization exists
        result = await db.execute(
            select(Organization)
            .where(Organization.id == org_id)
            .where(Organization.deleted_at.is_(None))
        )
        org = result.scalar_one_or_none()
        
        if not org:
            raise NotFoundError("Organization")
        
        # Check membership
        result = await db.execute(
            select(OrganizationMembership)
            .where(OrganizationMembership.org_id == org_id)
            .where(OrganizationMembership.user_id == user.id)
        )
        membership = result.scalar_one_or_none()
        
        if not membership:
            raise AuthorizationError("You are not a member of this organization")
        
        # Check role if required
        if self.required_role:
            user_level = self._role_hierarchy.get(membership.role, 0)
            required_level = self._role_hierarchy.get(self.required_role, 0)
            
            if user_level < required_level:
                raise AuthorizationError(
                    f"This action requires {self.required_role.value} role or higher"
                )
        
        return membership


# Pre-configured dependency instances
require_viewer = OrgMembershipChecker(OrgRole.VIEWER)
require_member = OrgMembershipChecker(OrgRole.MEMBER)
require_admin = OrgMembershipChecker(OrgRole.ADMIN)
require_owner = OrgMembershipChecker(OrgRole.OWNER)

# Type aliases
OrgViewer = Annotated[OrganizationMembership, Depends(require_viewer)]
OrgMember = Annotated[OrganizationMembership, Depends(require_member)]
OrgAdmin = Annotated[OrganizationMembership, Depends(require_admin)]
OrgOwner = Annotated[OrganizationMembership, Depends(require_owner)]


def get_client_ip(request: Request) -> str | None:
    """Extract client IP from request.
    
    Args:
        request: FastAPI request object.
        
    Returns:
        Client IP address or None.
    """
    # Check X-Forwarded-For header first (for proxied requests)
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    
    # Fall back to direct client
    if request.client:
        return request.client.host
    
    return None
