"""Unit tests for audit service."""

import pytest
from uuid import uuid4

from app.services.audit import AuditService
from app.models.logs import AuditAction


@pytest.mark.asyncio
async def test_audit_log_generic(test_db):
    """Test generic audit logging."""
    service = AuditService()
    
    audit_log = await service.log(
        db=test_db,
        action=AuditAction.USER_CREATED,
        resource_type="user",
        resource_id=uuid4(),
        user_id=uuid4(),
        org_id=uuid4(),
        changes={"email": "test@example.com"},
        ip_address="127.0.0.1",
        user_agent="test-agent",
    )
    
    assert audit_log.action == AuditAction.USER_CREATED
    assert audit_log.resource_type == "user"
    assert audit_log.ip_address == "127.0.0.1"
    assert audit_log.user_agent == "test-agent"
    
    await test_db.commit()


@pytest.mark.asyncio
async def test_audit_log_document_uploaded(test_db, test_user, test_org):
    """Test document upload audit logging."""
    service = AuditService()
    
    doc_id = uuid4()
    audit_log = await service.log_document_uploaded(
        db=test_db,
        doc_id=doc_id,
        user_id=test_user.id,
        org_id=test_org.id,
        filename="test.pdf",
    )
    
    assert audit_log.action == AuditAction.DOCUMENT_UPLOADED
    assert audit_log.resource_type == "document"
    assert audit_log.resource_id == doc_id
    assert audit_log.user_id == test_user.id
    assert audit_log.org_id == test_org.id
    
    await test_db.commit()


