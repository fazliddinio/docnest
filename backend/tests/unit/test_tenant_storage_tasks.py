"""High: storage keys and Celery cleanup must enforce org scope."""

from uuid import uuid4

import pytest

from app.services.storage import StorageService
from app.services.tenant import assert_storage_key_belongs_to_org, filter_doc_ids_for_org
from app.tasks import document_tasks as task_module
from tests.unit.tenant_isolation_helpers import make_tenant_test_db, seed_two_orgs_with_chunks


@pytest.mark.asyncio
async def test_filter_doc_ids_for_org_drops_foreign_ids():
    factory = await make_tenant_test_db()
    org_a, _chunk_a, org_b, _chunk_b = await seed_two_orgs_with_chunks(factory)

    async with factory() as db:
        from sqlalchemy import select

        from app.models.document import Document

        doc_b = (
            await db.execute(select(Document).where(Document.org_id == org_b.id))
        ).scalar_one()
        filtered = await filter_doc_ids_for_org(db, org_a.id, [doc_b.id])

    assert filtered == []


def test_storage_download_rejects_foreign_org_key(tmp_path):
    org_id = uuid4()
    other_org = uuid4()
    service = StorageService.__new__(StorageService)
    service.storage_type = "local"
    service.base_path = tmp_path

    with pytest.raises(PermissionError):
        service.download_file(f"{other_org}/file.pdf", org_id=org_id)


def test_delete_document_resources_task_rejects_mismatched_storage_key():
    org_id = uuid4()
    other_org = uuid4()
    doc_id = uuid4()

    result = task_module.delete_document_resources_task(
        str(doc_id),
        str(org_id),
        f"{other_org}/{doc_id}/file.pdf",
    )

    assert result["status"] == "error"
    assert "organization" in result["message"].lower()
