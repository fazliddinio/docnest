"""Tests for database models.

Tests cover:
- Model creation and relationships
- Enum values
- Computed properties
- Soft delete behavior
"""

import pytest
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from app.models.user import User, RefreshToken
from app.models.organization import Organization, OrganizationMembership, OrgRole
from app.models.document import Document, DocumentChunk, DocStatus, DocCategory
from app.models.logs import SearchLog, RAGLog, AuditLog, AuditAction, SearchMode
from app.models.subscription import Plan, PlanTier, OrganizationSubscription


class TestUserModel:
    """Tests for User model."""

    async def test_create_user(self, test_db):
        """Test creating a user."""
        from app.core.security import hash_password
        
        user = User(
            id=uuid4(),
            email="model@test.com",
            password_hash=hash_password("password"),
            name="Model Test",
            is_active=True,
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
        )
        test_db.add(user)
        await test_db.commit()
        
        assert user.id is not None
        assert user.email == "model@test.com"


class TestRefreshTokenModel:
    """Tests for RefreshToken model."""

    async def test_token_is_expired(self, test_db, test_user):
        """Test is_expired property."""
        token = RefreshToken(
            id=uuid4(),
            user_id=test_user.id,
            token_hash="hash",
            expires_at=datetime.now(timezone.utc) - timedelta(hours=1),
            created_at=datetime.now(timezone.utc),
        )
        test_db.add(token)
        await test_db.commit()
        
        assert token.is_expired is True

    async def test_token_not_expired(self, test_db, test_user):
        """Test is_expired property for valid token."""
        token = RefreshToken(
            id=uuid4(),
            user_id=test_user.id,
            token_hash="hash",
            expires_at=datetime.now(timezone.utc) + timedelta(hours=1),
            created_at=datetime.now(timezone.utc),
        )
        test_db.add(token)
        await test_db.commit()
        
        assert token.is_expired is False

    async def test_token_is_revoked(self, test_db, test_user):
        """Test is_revoked property."""
        token = RefreshToken(
            id=uuid4(),
            user_id=test_user.id,
            token_hash="hash",
            expires_at=datetime.now(timezone.utc) + timedelta(hours=1),
            revoked_at=datetime.now(timezone.utc),
            created_at=datetime.now(timezone.utc),
        )
        test_db.add(token)
        await test_db.commit()
        
        assert token.is_revoked is True

    async def test_token_is_valid(self, test_db, test_user):
        """Test is_valid property."""
        token = RefreshToken(
            id=uuid4(),
            user_id=test_user.id,
            token_hash="hash",
            expires_at=datetime.now(timezone.utc) + timedelta(hours=1),
            created_at=datetime.now(timezone.utc),
        )
        test_db.add(token)
        await test_db.commit()
        
        assert token.is_valid is True


class TestOrganizationModel:
    """Tests for Organization model."""

    async def test_create_organization(self, test_db, test_user):
        """Test creating an organization."""
        org = Organization(
            id=uuid4(),
            name="Test Org",
            slug="test-org",
            created_by_user_id=test_user.id,
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
        )
        test_db.add(org)
        await test_db.commit()
        
        assert org.id is not None
        assert org.slug == "test-org"


class TestOrganizationMembershipModel:
    """Tests for OrganizationMembership model."""

    async def test_is_owner(self, test_db, test_user, test_org):
        """Test is_owner property."""
        from sqlalchemy import select
        
        result = await test_db.execute(
            select(OrganizationMembership).where(
                OrganizationMembership.user_id == test_user.id,
                OrganizationMembership.org_id == test_org.id,
            )
        )
        membership = result.scalar_one()
        
        assert membership.is_owner is True

    async def test_is_admin(self, test_db, test_user, test_org, create_user):
        """Test is_admin property."""
        admin = await create_user(email="admin@test.com")
        
        membership = OrganizationMembership(
            id=uuid4(),
            org_id=test_org.id,
            user_id=admin.id,
            role=OrgRole.ADMIN,
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
        )
        test_db.add(membership)
        await test_db.commit()
        
        assert membership.is_admin is True
        assert membership.is_owner is False

    async def test_can_edit(self, test_db, test_user, test_org, create_user):
        """Test can_edit property."""
        viewer = await create_user(email="viewer@test.com")
        
        membership = OrganizationMembership(
            id=uuid4(),
            org_id=test_org.id,
            user_id=viewer.id,
            role=OrgRole.VIEWER,
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
        )
        test_db.add(membership)
        await test_db.commit()
        
        assert membership.can_edit is False


class TestDocumentModel:
    """Tests for Document model."""

    async def test_create_document(self, test_db, test_user, test_org):
        """Test creating a document."""
        doc = Document(
            id=uuid4(),
            org_id=test_org.id,
            uploaded_by_user_id=test_user.id,
            filename="test.pdf",
            original_filename="Test.pdf",
            storage_key="key/test.pdf",
            storage_bucket="bucket",
            mime_type="application/pdf",
            size_bytes=1024,
            status=DocStatus.UPLOADED,
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
        )
        test_db.add(doc)
        await test_db.commit()
        
        assert doc.id is not None
        assert doc.status == DocStatus.UPLOADED

    async def test_document_soft_delete(self, test_db, test_document):
        """Test soft delete sets deleted_at."""
        test_document.deleted_at = datetime.now(timezone.utc)
        await test_db.commit()
        
        assert test_document.deleted_at is not None


class TestDocStatusEnum:
    """Tests for DocStatus enum."""

    def test_status_values(self):
        """Test all expected status values exist."""
        assert DocStatus.UPLOADED.value == "uploaded"
        assert DocStatus.PARSING.value == "parsing"
        assert DocStatus.PARSED.value == "parsed"
        assert DocStatus.INDEXING.value == "indexing"
        assert DocStatus.INDEXED.value == "indexed"
        assert DocStatus.FAILED.value == "failed"


class TestDocCategoryEnum:
    """Tests for DocCategory enum."""

    def test_category_values(self):
        """Test all expected category values exist."""
        assert DocCategory.CONTRACT.value == "contract"
        assert DocCategory.POLICY.value == "policy"
        assert DocCategory.REPORT.value == "report"
        assert DocCategory.MANUAL.value == "manual"
        assert DocCategory.PRESENTATION.value == "presentation"
        assert DocCategory.SPREADSHEET.value == "spreadsheet"
        assert DocCategory.OTHER.value == "other"


class TestOrgRoleEnum:
    """Tests for OrgRole enum."""

    def test_role_values(self):
        """Test all expected role values exist."""
        assert OrgRole.OWNER.value == "owner"
        assert OrgRole.ADMIN.value == "admin"
        assert OrgRole.MEMBER.value == "member"
        assert OrgRole.VIEWER.value == "viewer"


class TestLogsModels:
    """Tests for logging models."""

    async def test_search_log(self, test_db, test_user, test_org):
        """Test creating a search log."""
        log = SearchLog(
            id=uuid4(),
            org_id=test_org.id,
            user_id=test_user.id,
            query_text="test query",
            search_mode=SearchMode.HYBRID,
            result_count=5,
            latency_ms=100,
            created_at=datetime.now(timezone.utc),
        )
        test_db.add(log)
        await test_db.commit()
        
        assert log.id is not None

    async def test_rag_log(self, test_db, test_user, test_org):
        """Test creating a RAG log."""
        log = RAGLog(
            id=uuid4(),
            org_id=test_org.id,
            user_id=test_user.id,
            question="What is this?",
            answer_text="This is the answer.",
            answer_length=19,
            retrieved_chunk_ids=[str(uuid4())],
            model_used="gpt-4",
            tokens_in=100,
            tokens_out=50,
            latency_ms=500,
            created_at=datetime.now(timezone.utc),
        )
        test_db.add(log)
        await test_db.commit()
        
        assert log.id is not None

    async def test_audit_log(self, test_db, test_user, test_org):
        """Test creating an audit log."""
        log = AuditLog(
            id=uuid4(),
            org_id=test_org.id,
            user_id=test_user.id,
            action=AuditAction.DOCUMENT_UPLOADED,
            resource_type="document",
            resource_id=uuid4(),
            changes={"filename": "test.pdf"},
            created_at=datetime.now(timezone.utc),
        )
        test_db.add(log)
        await test_db.commit()
        
        assert log.id is not None


class TestAuditActionEnum:
    """Tests for AuditAction enum."""

    def test_action_values(self):
        """Test expected action values exist."""
        assert AuditAction.USER_CREATED.value == "user.created"
        assert AuditAction.ORG_CREATED.value == "org.created"
        assert AuditAction.DOCUMENT_UPLOADED.value == "document.uploaded"
        assert AuditAction.DOCUMENT_DELETED.value == "document.deleted"
        assert AuditAction.MEMBER_ADDED.value == "member.added"
        assert AuditAction.MEMBER_REMOVED.value == "member.removed"
