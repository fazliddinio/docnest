"""Multi-tenant isolation helpers."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.document import Document


def assert_storage_key_belongs_to_org(storage_key: str, org_id: UUID) -> None:
    """Ensure an object key is prefixed with the tenant org ID."""
    expected_prefix = f"{org_id}/"
    if not storage_key.startswith(expected_prefix):
        raise PermissionError(
            f"Storage key is not scoped to organization {org_id}"
        )


async def filter_doc_ids_for_org(
    db: AsyncSession,
    org_id: UUID,
    doc_ids: list[UUID] | None,
) -> list[UUID] | None:
    """Return only document IDs that belong to the organization.

    Foreign or soft-deleted document IDs are dropped so callers cannot
    use another tenant's IDs in filters.
    """
    if not doc_ids:
        return doc_ids

    result = await db.execute(
        select(Document.id)
        .where(Document.org_id == org_id)
        .where(Document.id.in_(doc_ids))
        .where(Document.deleted_at.is_(None))
    )
    return list(result.scalars().all())
