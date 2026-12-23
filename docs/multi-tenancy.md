# Multi-Tenancy

DocNest isolates data by **organization**. Every user belongs to one or more orgs via `organization_memberships` with roles (`owner`, `admin`, `member`, `viewer`).

## Isolation model

```mermaid
flowchart TB
    User[User] --> Mem[OrganizationMembership]
    Mem --> Org[Organization]
    Org --> Doc[Documents]
    Doc --> Chunk[DocumentChunks]
    Doc --> S3Key["S3 key: {org_id}/{doc_id}/…"]
    Chunk --> Qdrant["Qdrant vector payload.org_id"]
```

**Guarantee:** API handlers never trust client-supplied `org_id` alone — they verify membership and scope all reads/writes to that org.

**Non-guarantee:** Users **within the same org** share document access according to role. Poisoned documents can affect other members in that org (see [security.md](security.md)).

---

## Enforcement layers

### 1. API authentication and RBAC

**File:** `backend/app/api/deps.py`

| Dependency | Checks |
|------------|--------|
| `get_current_user` | Valid JWT access token, active user |
| `OrgMembershipChecker` | User is member of `{org_id}` path param |
| `OrgViewer` / `OrgMember` / `OrgAdmin` / `OrgOwner` | Minimum role for endpoint |

Example — all org-scoped routes use path param + membership:

```python
# Pattern used across app/api/v1/*.py
async def list_documents(
    org_id: UUID,
    membership: OrgViewer,  # ← enforces membership
    db: AsyncSession = Depends(get_db),
): ...
```

**Verify:** Tenant isolation tests:

```bash
cd backend && uv run pytest tests/test_api_tenant_isolation.py tests/unit/test_tenant_*.py -q
```

---

### 2. PostgreSQL row scope

**Models carry `org_id`:** `documents`, `document_chunks`, `document_pages`, etc.

**Semantic search hydration** joins chunks to documents and filters:

```python
# app/services/search.py — _hydrate_chunks
.where(DocumentChunk.org_id == org_id)
.where(Document.deleted_at.is_(None))
```

**Foreign doc_id filter stripping:**

```python
# app/services/tenant.py
doc_ids = await filter_doc_ids_for_org(db, org_id, requested_doc_ids)
# Drops IDs that belong to other orgs or are soft-deleted
```

Used by search and RAG when clients pass `filters.doc_ids`.

---

### 3. Object storage

**Key format:** `{org_id}/{document_id}/{filename}`

**Enforcement:**

```python
# app/services/tenant.py
def assert_storage_key_belongs_to_org(storage_key: str, org_id: UUID) -> None:
    if not storage_key.startswith(f"{org_id}/"):
        raise PermissionError(...)
```

Called on download/delete in `storage.py` and at start of Celery parse (`document_tasks.py`).

---

### 4. Qdrant vectors

Every upsert includes payload field `org_id`. Every search/delete applies a filter:

```python
# app/services/qdrant.py
models.FieldCondition(key="org_id", match=models.MatchValue(value=str(org_id)))
```

**Delete requires org_id** — prevents cross-tenant vector deletion by doc_id alone:

```python
await qdrant_service.delete_by_doc_id(doc_id, org_id)
```

**Tests:**

```bash
cd backend && uv run pytest tests/unit/test_tenant_qdrant_delete.py tests/unit/test_tenant_semantic_search.py -q
```

---

### 5. Celery tasks

Workers load documents by ID but re-check storage key org prefix before reading bytes. Index jobs inherit `document.org_id` on all chunk rows and Qdrant payloads.

---

## Role matrix (summary)

| Action | viewer | member | admin | owner |
|--------|--------|--------|-------|-------|
| Search / RAG | ✓ | ✓ | ✓ | ✓ |
| Upload documents | — | ✓ | ✓ | ✓ |
| Delete or reindex documents | — | — | ✓ | ✓ |
| Invite members | — | — | ✓ | ✓ |
| Change member roles | — | — | — | ✓ |

Exact enforcement is per-route in `app/api/v1/`. When in doubt, grep for `OrgViewer`, `OrgMember`, etc.

---

## Soft delete

Documents set `deleted_at` instead of hard delete. Queries exclude soft-deleted rows; Qdrant vectors should be removed on delete task (verify in `documents.py` delete handler).

---

## Checklist for new features

When adding a code path that reads or writes tenant data:

- [ ] Route uses `Org*` dependency with correct minimum role
- [ ] SQL queries filter by `org_id` from path (not body)
- [ ] User-supplied doc/chunk IDs validated via `filter_doc_ids_for_org`
- [ ] Storage keys use `{org_id}/` prefix and `assert_storage_key_belongs_to_org`
- [ ] Qdrant operations include `org_id` filter
- [ ] Add or extend test in `tests/unit/test_tenant_*` or `tests/test_api_tenant_isolation.py`

---

## Related

- [Security threat model](security.md)
- [Architecture](architecture.md)
