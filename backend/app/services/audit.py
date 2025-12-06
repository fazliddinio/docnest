"""Audit logging service for compliance and security tracking."""

from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.logs import AuditAction, AuditLog


class AuditService:
    """Service for audit logging."""
    
    async def log(
        self,
        db: AsyncSession,
        action: AuditAction,
        resource_type: str,
        resource_id: UUID | None = None,
        user_id: UUID | None = None,
        org_id: UUID | None = None,
        changes: dict[str, Any] | None = None,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> AuditLog:
        """Log an audit event.
        
        Args:
            db: Database session.
            action: The action being logged.
            resource_type: Type of resource (user, document, etc.).
            resource_id: ID of the resource.
            user_id: ID of the user performing the action.
            org_id: Organization ID.
            changes: Dictionary of changes made.
            ip_address: Client IP address.
            user_agent: Client user agent.
            
        Returns:
            The created AuditLog record.
        """
        audit_log = AuditLog(
            org_id=org_id,
            user_id=user_id,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            changes=changes or {},
            ip_address=ip_address,
            user_agent=user_agent,
            created_at=datetime.now(timezone.utc),
        )
        db.add(audit_log)
        await db.flush()
        return audit_log
    
    async def log_user_created(
        self,
        db: AsyncSession,
        user_id: UUID,
        email: str,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> AuditLog:
        """Log user creation."""
        return await self.log(
            db=db,
            action=AuditAction.USER_CREATED,
            resource_type="user",
            resource_id=user_id,
            user_id=user_id,
            changes={"email": email},
            ip_address=ip_address,
            user_agent=user_agent,
        )
    
    async def log_org_created(
        self,
        db: AsyncSession,
        org_id: UUID,
        user_id: UUID,
        org_name: str,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> AuditLog:
        """Log organization creation."""
        return await self.log(
            db=db,
            action=AuditAction.ORG_CREATED,
            resource_type="organization",
            resource_id=org_id,
            user_id=user_id,
            org_id=org_id,
            changes={"name": org_name},
            ip_address=ip_address,
            user_agent=user_agent,
        )
    
    async def log_document_uploaded(
        self,
        db: AsyncSession,
        doc_id: UUID,
        user_id: UUID,
        org_id: UUID,
        filename: str,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> AuditLog:
        """Log document upload."""
        return await self.log(
            db=db,
            action=AuditAction.DOCUMENT_UPLOADED,
            resource_type="document",
            resource_id=doc_id,
            user_id=user_id,
            org_id=org_id,
            changes={"filename": filename},
            ip_address=ip_address,
            user_agent=user_agent,
        )
    
    async def log_document_deleted(
        self,
        db: AsyncSession,
        doc_id: UUID,
        user_id: UUID,
        org_id: UUID,
        filename: str,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> AuditLog:
        """Log document deletion."""
        return await self.log(
            db=db,
            action=AuditAction.DOCUMENT_DELETED,
            resource_type="document",
            resource_id=doc_id,
            user_id=user_id,
            org_id=org_id,
            changes={"filename": filename},
            ip_address=ip_address,
            user_agent=user_agent,
        )
    
    async def log_member_added(
        self,
        db: AsyncSession,
        org_id: UUID,
        user_id: UUID,
        invited_user_id: UUID,
        role: str,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> AuditLog:
        """Log member addition."""
        return await self.log(
            db=db,
            action=AuditAction.MEMBER_ADDED,
            resource_type="membership",
            resource_id=invited_user_id,
            user_id=user_id,
            org_id=org_id,
            changes={"role": role},
            ip_address=ip_address,
            user_agent=user_agent,
        )
    
    async def log_member_removed(
        self,
        db: AsyncSession,
        org_id: UUID,
        user_id: UUID,
        removed_user_id: UUID,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> AuditLog:
        """Log member removal."""
        return await self.log(
            db=db,
            action=AuditAction.MEMBER_REMOVED,
            resource_type="membership",
            resource_id=removed_user_id,
            user_id=user_id,
            org_id=org_id,
            ip_address=ip_address,
            user_agent=user_agent,
        )
    
    async def log_member_role_changed(
        self,
        db: AsyncSession,
        org_id: UUID,
        user_id: UUID,
        target_user_id: UUID,
        old_role: str,
        new_role: str,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> AuditLog:
        """Log member role change."""
        return await self.log(
            db=db,
            action=AuditAction.MEMBER_ROLE_CHANGED,
            resource_type="membership",
            resource_id=target_user_id,
            user_id=user_id,
            org_id=org_id,
            changes={"old_role": old_role, "new_role": new_role},
            ip_address=ip_address,
            user_agent=user_agent,
        )


# Singleton instance
audit_service = AuditService()
