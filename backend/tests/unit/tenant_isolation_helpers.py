"""Shared fixtures for tenant isolation unit tests."""

from __future__ import annotations

from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from app.core.database import Base
from app.models.document import Document, DocumentChunk
from app.models.organization import Organization, OrganizationMembership, OrgRole
from app.models.user import User


async def make_tenant_test_db() -> async_sessionmaker[AsyncSession]:
    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    return async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


async def seed_two_orgs_with_chunks(
    factory: async_sessionmaker[AsyncSession],
) -> tuple[Organization, DocumentChunk, Organization, DocumentChunk]:
    async with factory() as db:
        user = User(
            id=uuid4(),
            email="u@example.com",
            password_hash="x",
            name="U",
            is_active=True,
            email_verified=True,
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
        )
        org_a = Organization(
            id=uuid4(),
            name="Org A",
            slug="org-a",
            created_by_user_id=user.id,
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
        )
        org_b = Organization(
            id=uuid4(),
            name="Org B",
            slug="org-b",
            created_by_user_id=user.id,
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
        )
        db.add_all([user, org_a, org_b])
        await db.flush()
        db.add(
            OrganizationMembership(
                id=uuid4(),
                org_id=org_a.id,
                user_id=user.id,
                role=OrgRole.OWNER,
                invitation_accepted_at=datetime.now(timezone.utc),
                created_at=datetime.now(timezone.utc),
                updated_at=datetime.now(timezone.utc),
            )
        )

        doc_a = Document(
            id=uuid4(),
            org_id=org_a.id,
            uploaded_by_user_id=user.id,
            filename="a.pdf",
            original_filename="a.pdf",
            storage_key=f"{org_a.id}/a.pdf",
            storage_bucket="bucket",
            mime_type="application/pdf",
            size_bytes=1,
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
        )
        doc_b = Document(
            id=uuid4(),
            org_id=org_b.id,
            uploaded_by_user_id=user.id,
            filename="b.pdf",
            original_filename="b.pdf",
            storage_key=f"{org_b.id}/b.pdf",
            storage_bucket="bucket",
            mime_type="application/pdf",
            size_bytes=1,
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
        )
        db.add_all([doc_a, doc_b])
        await db.flush()

        chunk_a = DocumentChunk(
            id=uuid4(),
            doc_id=doc_a.id,
            org_id=org_a.id,
            chunk_index=0,
            text="Org A secret content",
            text_tokens=4,
            embedding_model="test-model",
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
        )
        chunk_b = DocumentChunk(
            id=uuid4(),
            doc_id=doc_b.id,
            org_id=org_b.id,
            chunk_index=0,
            text="Org B secret content",
            text_tokens=4,
            embedding_model="test-model",
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
        )
        db.add_all([chunk_a, chunk_b])
        await db.commit()
        return org_a, chunk_a, org_b, chunk_b
