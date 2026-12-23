"""Pytest configuration and comprehensive test fixtures.

This module provides shared fixtures for all tests following best practices:
- Isolated test database per test function
- Authenticated client fixtures
- Factory fixtures for creating test data
- No external services: Redis and Qdrant are in-memory, Celery uses the memory broker,
  and pytest-socket (see pyproject.toml) fails any test that opens a network connection
"""

import os
import tempfile

# Settings are read when the app is imported. Real environment variables beat .env, so
# these values also stop a developer's own .env (and API keys) from leaking into tests.
os.environ.update(
    {
        "ENVIRONMENT": "development",
        "DATABASE_URL": "sqlite+aiosqlite:///:memory:",
        "REDIS_URL": "redis://localhost:6379/0",
        "OPENAI_API_KEY": "",
        "OPENAI_EMBEDDING_API_KEY": "",
        "COHERE_API_KEY": "",
        "EMBEDDING_PROVIDER": "local",
        "SEARCH_RERANKER": "lexical",
        "STORAGE_TYPE": "local",
        "STORAGE_LOCAL_PATH": tempfile.mkdtemp(prefix="docnest-tests-"),
        "OTEL_CONSOLE_EXPORT": "false",
    }
)

from collections.abc import AsyncGenerator
from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import app.core.redis as redis_module
import fakeredis
import pytest
from app.celery_app import celery_app
from app.core.database import Base, get_db
from app.core.security import create_access_token, hash_password
from app.main import app
from app.models.document import DocCategory, DocStatus, Document
from app.models.organization import Organization, OrganizationMembership, OrgRole
from app.models.user import User
from app.services.qdrant import qdrant_service
from httpx import ASGITransport, AsyncClient
from qdrant_client import AsyncQdrantClient
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

celery_app.conf.update(broker_url="memory://", result_backend="cache+memory://")

# -----------------------------------------------------------------------------
# In-memory infrastructure
# -----------------------------------------------------------------------------


@pytest.fixture(autouse=True)
def in_memory_services(monkeypatch: pytest.MonkeyPatch) -> None:
    """Fresh Redis and Qdrant for every test, so counters and vectors never carry over."""
    monkeypatch.setattr(redis_module, "_pool", fakeredis.FakeAsyncRedis().connection_pool)
    monkeypatch.setattr(qdrant_service, "_async_client", AsyncQdrantClient(location=":memory:"))


# -----------------------------------------------------------------------------
# Database Fixtures
# -----------------------------------------------------------------------------

TEST_DATABASE_URL = "sqlite+aiosqlite:///:memory:"


@pytest.fixture(scope="function")
async def test_engine():
    """Create isolated test database engine."""
    engine = create_async_engine(
        TEST_DATABASE_URL,
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    yield engine

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)

    await engine.dispose()


@pytest.fixture(scope="function")
async def test_db(test_engine) -> AsyncGenerator[AsyncSession, None]:
    """Create test database session."""
    async_session = sessionmaker(test_engine, class_=AsyncSession, expire_on_commit=False)

    async with async_session() as session:
        yield session


@pytest.fixture(scope="function")
async def client(test_db: AsyncSession) -> AsyncGenerator[AsyncClient, None]:
    """Create test client with overridden database."""

    async def override_get_db():
        yield test_db

    app.dependency_overrides[get_db] = override_get_db

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac

    app.dependency_overrides.clear()


# -----------------------------------------------------------------------------
# User & Auth Fixtures
# -----------------------------------------------------------------------------


@pytest.fixture
def user_password() -> str:
    """Standard test password meeting all requirements."""
    return "SecurePass123!@#"


@pytest.fixture
def user_data(user_password: str) -> dict:
    """Sample user registration data."""
    return {
        "email": "test@example.com",
        "name": "Test User",
        "password": user_password,
        "organization_name": "Test Organization",
    }


@pytest.fixture
async def test_user(test_db: AsyncSession, user_password: str) -> User:
    """Create and return a test user."""
    user = User(
        id=uuid4(),
        email="user@test.com",
        password_hash=hash_password(user_password),
        name="Test User",
        is_active=True,
        email_verified=True,
        created_at=datetime.now(UTC),
        updated_at=datetime.now(UTC),
    )
    test_db.add(user)
    await test_db.commit()
    await test_db.refresh(user)
    return user


@pytest.fixture
async def test_org(test_db: AsyncSession, test_user: User) -> Organization:
    """Create and return a test organization."""
    org = Organization(
        id=uuid4(),
        name="Test Organization",
        slug="test-organization",
        created_by_user_id=test_user.id,
        created_at=datetime.now(UTC),
        updated_at=datetime.now(UTC),
    )
    test_db.add(org)
    await test_db.flush()

    # Create owner membership
    membership = OrganizationMembership(
        id=uuid4(),
        org_id=org.id,
        user_id=test_user.id,
        role=OrgRole.OWNER,
        invitation_accepted_at=datetime.now(UTC),
        created_at=datetime.now(UTC),
        updated_at=datetime.now(UTC),
    )
    test_db.add(membership)
    await test_db.commit()
    await test_db.refresh(org)
    return org


@pytest.fixture
def auth_headers(test_user: User) -> dict:
    """Generate auth headers for authenticated requests."""
    token = create_access_token(data={"sub": str(test_user.id)})
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
async def auth_client(
    client: AsyncClient,
    test_user: User,
    test_org: Organization,
    auth_headers: dict,
) -> AsyncClient:
    """Return client with auth headers configured."""
    client.headers.update(auth_headers)
    return client


# -----------------------------------------------------------------------------
# Document Fixtures
# -----------------------------------------------------------------------------


@pytest.fixture
async def test_document(
    test_db: AsyncSession,
    test_user: User,
    test_org: Organization,
) -> Document:
    """Create and return a test document."""
    doc = Document(
        id=uuid4(),
        org_id=test_org.id,
        uploaded_by_user_id=test_user.id,
        filename="test_document.pdf",
        original_filename="Test Document.pdf",
        storage_key=f"{test_org.id}/test/test_document.pdf",
        storage_bucket="test-bucket",
        mime_type="application/pdf",
        size_bytes=1024,
        status=DocStatus.INDEXED,
        category=DocCategory.REPORT,
        page_count=5,
        created_at=datetime.now(UTC),
        updated_at=datetime.now(UTC),
    )
    test_db.add(doc)
    await test_db.commit()
    await test_db.refresh(doc)
    return doc


@pytest.fixture
def sample_pdf_content() -> bytes:
    """Return minimal valid PDF content for testing."""
    return b"%PDF-1.4\n1 0 obj\n<<\n/Type /Catalog\n/Pages 2 0 R\n>>\nendobj\n"


# -----------------------------------------------------------------------------
# Service Mocks
# -----------------------------------------------------------------------------


@pytest.fixture
def mock_storage_service():
    """Mock storage service for tests."""
    with patch("app.services.storage.storage_service") as mock:
        mock.upload_file = MagicMock(return_value=None)
        mock.download_file = MagicMock(return_value=b"test content")
        mock.delete_file = MagicMock(return_value=None)
        mock.file_exists = MagicMock(return_value=True)
        yield mock


@pytest.fixture
def mock_embeddings_service():
    """Mock embeddings service for tests."""
    # Patch where it's used (search.py imports it at module level)
    with (
        patch("app.services.search.embeddings_service") as mock1,
        patch("app.services.embeddings.embeddings_service") as mock2,
    ):
        for mock in [mock1, mock2]:
            mock.embed_text = AsyncMock(return_value=[0.1] * 1536)
            mock.embed_texts = AsyncMock(return_value=[[0.1] * 1536])
        yield mock1


@pytest.fixture
def mock_qdrant_service():
    """Mock Qdrant service for tests."""
    # Patch where it's used (search.py imports it at module level)
    with (
        patch("app.services.search.qdrant_service") as mock1,
        patch("app.services.qdrant.qdrant_service") as mock2,
    ):
        for mock in [mock1, mock2]:
            mock.ensure_collection = AsyncMock()
            mock.upsert_vectors = AsyncMock()
            mock.search = AsyncMock(return_value=[])
            mock.delete_by_doc_id = AsyncMock()
        yield mock1


@pytest.fixture
def mock_openai():
    """Mock OpenAI client for tests."""
    with patch("app.services.rag.AsyncOpenAI") as mock:
        mock_instance = MagicMock()
        mock_instance.chat.completions.create = AsyncMock(
            return_value=MagicMock(
                choices=[MagicMock(message=MagicMock(content="Test answer"))],
                usage=MagicMock(prompt_tokens=100, completion_tokens=50),
            )
        )
        mock.return_value = mock_instance
        yield mock


# -----------------------------------------------------------------------------
# Factory Fixtures
# -----------------------------------------------------------------------------


@pytest.fixture
def create_user(test_db: AsyncSession, user_password: str):
    """Factory fixture to create users on demand."""

    async def _create_user(
        email: str = None,
        name: str = "Test User",
        is_active: bool = True,
    ) -> User:
        user = User(
            id=uuid4(),
            email=email or f"user-{uuid4().hex[:8]}@test.com",
            password_hash=hash_password(user_password),
            name=name,
            is_active=is_active,
            email_verified=True,
            created_at=datetime.now(UTC),
            updated_at=datetime.now(UTC),
        )
        test_db.add(user)
        await test_db.commit()
        await test_db.refresh(user)
        return user

    return _create_user


@pytest.fixture
def create_org(test_db: AsyncSession):
    """Factory fixture to create organizations on demand."""

    async def _create_org(
        name: str = None,
        owner: User = None,
    ) -> Organization:
        org_id = uuid4()
        org = Organization(
            id=org_id,
            name=name or f"Org-{org_id.hex[:8]}",
            slug=f"org-{org_id.hex[:8]}".lower(),
            created_by_user_id=owner.id if owner else None,
            created_at=datetime.now(UTC),
            updated_at=datetime.now(UTC),
        )
        test_db.add(org)

        if owner:
            membership = OrganizationMembership(
                id=uuid4(),
                org_id=org.id,
                user_id=owner.id,
                role=OrgRole.OWNER,
                invitation_accepted_at=datetime.now(UTC),
                created_at=datetime.now(UTC),
                updated_at=datetime.now(UTC),
            )
            test_db.add(membership)

        await test_db.commit()
        await test_db.refresh(org)
        return org

    return _create_org


@pytest.fixture
def create_document(test_db: AsyncSession):
    """Factory fixture to create documents on demand."""

    async def _create_document(
        org: Organization,
        user: User,
        filename: str = "test.pdf",
        status: DocStatus = DocStatus.INDEXED,
    ) -> Document:
        doc = Document(
            id=uuid4(),
            org_id=org.id,
            uploaded_by_user_id=user.id,
            filename=filename,
            original_filename=filename,
            storage_key=f"{org.id}/{uuid4()}/{filename}",
            storage_bucket="test-bucket",
            mime_type="application/pdf",
            size_bytes=1024,
            status=status,
            page_count=1,
            created_at=datetime.now(UTC),
            updated_at=datetime.now(UTC),
        )
        test_db.add(doc)
        await test_db.commit()
        await test_db.refresh(doc)
        return doc

    return _create_document
