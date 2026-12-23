"""Audit logging service for compliance and security tracking.

Only the helpers actually invoked by API endpoints are kept. The
generic `log()` method is the building block — add new
`log_<action>` wrappers here as new audit-emitting endpoints land,
rather than carrying speculative helpers.
"""

from datetime import UTC, datetime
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
            created_at=datetime.now(UTC),
        )
        db.add(audit_log)
        await db.flush()
        return audit_log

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

    async def log_security_event(
        self,
        db: AsyncSession,
        *,
        event: str,
        org_id: UUID | None = None,
        user_id: UUID | None = None,
        details: dict | None = None,
    ) -> AuditLog:
        """Audit security-relevant events (injection blocks, tool calls, etc.)."""
        action_map = {
            "output_blocked": AuditAction.SECURITY_OUTPUT_BLOCKED,
            "injection_detected": AuditAction.SECURITY_INJECTION_DETECTED,
            "tool_call_blocked": AuditAction.SECURITY_TOOL_CALL_BLOCKED,
        }
        action = action_map.get(event, AuditAction.SECURITY_INJECTION_DETECTED)
        return await self.log(
            db=db,
            action=action,
            resource_type="security",
            org_id=org_id,
            user_id=user_id,
            changes={"event": event, **(details or {})},
        )


# Singleton instance
audit_service = AuditService()
