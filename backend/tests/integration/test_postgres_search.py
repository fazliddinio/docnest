"""Keyword search on real PostgreSQL: the rest of the suite runs on SQLite.

    createdb docnest_test
    TEST_POSTGRES_URL=postgresql+asyncpg://user@localhost/docnest_test uv run pytest -m postgres

The database is wiped: use an empty one.
"""

import os
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from app.core.database import Base
from app.models.document import DocCategory, DocStatus, Document, DocumentChunk
from app.models.organization import Organization
from app.models.user import User
from app.services.search import search_service
from app.services.search_filters import SearchFilterParams
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

URL = os.environ.get("TEST_POSTGRES_URL")
pytestmark = [
    pytest.mark.postgres,
    pytest.mark.enable_socket,
    pytest.mark.skipif(not URL, reason="TEST_POSTGRES_URL is not set"),
]


@pytest.fixture
async def seeded():
    engine = create_async_engine(URL)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    async with async_sessionmaker(engine, expire_on_commit=False)() as db:
        user = User(id=uuid4(), email="a@example.com", password_hash="-", name="A")
        db.add(user)
        await db.flush()
        orgs = [
            Organization(id=uuid4(), name=n, slug=n, created_by_user_id=user.id)
            for n in ("one", "two")
        ]
        db.add_all(orgs)
        await db.flush()
        for org in orgs:
            doc = Document(
                id=uuid4(),
                org_id=org.id,
                uploaded_by_user_id=user.id,
                filename=f"{org.slug}.txt",
                original_filename=f"{org.slug}.txt",
                storage_key=f"{org.id}/x",
                storage_bucket="-",
                mime_type="text/plain",
                size_bytes=1,
                status=DocStatus.INDEXED,
                category=DocCategory.REPORT,
                doc_metadata={"tags": ["finance"]},
            )
            db.add(doc)
            await db.flush()
            db.add(
                DocumentChunk(
                    doc_id=doc.id,
                    org_id=org.id,
                    chunk_index=0,
                    text="The machine is serviced twice a year.",
                    text_tokens=8,
                    embedding_model="-",
                )
            )
        await db.commit()
        yield db, orgs[0], user
    await engine.dispose()


async def test_keyword_search_is_stemmed_and_scoped_to_the_organization(seeded):
    db, org, _ = seeded
    results = await search_service.keyword_search("servicing machines", org.id, db=db)
    assert [r.document_filename for r in results] == ["one.txt"]


async def test_every_metadata_filter_runs_on_postgres(seeded):
    db, org, user = seeded
    now = datetime.now(UTC)
    matching = {
        "categories": [DocCategory.REPORT],
        "mime_types": ["text/plain"],
        "uploaded_by_user_ids": [user.id],
        "tags": ["finance", "other"],
        "date_range_start": now - timedelta(days=1),
        "date_range_end": now + timedelta(days=1),
    }
    excluding = {
        "categories": [DocCategory.CONTRACT],
        "mime_types": ["application/pdf"],
        "uploaded_by_user_ids": [uuid4()],
        "tags": ["other"],
        "date_range_start": now + timedelta(days=1),
        "date_range_end": now - timedelta(days=1),
    }
    for expected, filters in ((1, matching), (0, excluding)):
        for name, value in filters.items():
            params = SearchFilterParams(**{name: value})
            results = await search_service.keyword_search("machine", org.id, db=db, filters=params)
            assert len(results) == expected, name
