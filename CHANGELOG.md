# Changelog

All notable changes to DocNest are documented here. Format based on [Keep a Changelog](https://keepachangelog.com/).

## Unreleased

### Added
- httpOnly cookie authentication through a Next.js proxy, streaming RAG UI, citation source viewer, error boundaries, trace ID propagation.
- Documentation under `docs/`, MIT license.
- `make check` runs every check locally, and before each push.
- The eval runs the real ingestion and answer code and is published with an honest offline baseline.
- Tests for retries, rate limiting, production settings and Postgres search.

### Changed
- Next.js 14 → 15 and React 18 → 19 (security fixes); python-jose and passlib replaced by PyJWT and bcrypt.
- Dependencies are managed with uv; one `pyproject.toml` and `uv.lock`.
- Files are stored on local disk by default. MinIO is no longer part of the compose file; any S3-compatible store works.
- The lexical reranker scores on the same 0 to 1 scale as the refusal threshold. Documents indexed with local embeddings must be indexed again.

### Removed
- CI workflows, pre-commit hooks, the monitoring stack and the production Docker and nginx files. This is a learning project that runs locally.

### Fixed
- Answers ignored `OPENAI_CHAT_MODEL` and always asked for `gpt-4-turbo`; answers made without a model were labelled with it too.
- The web app showed sample data as if it were real: activity, growth, invoices, notification settings and match percentages.
- Questions asked in the web app were not counted in the usage figures.
- Failed ingestion tasks were marked as successful, so they were never retried or dead-lettered.
- Document status events never showed updates written by the worker.
- Date and category filters, and searching before the first upload, returned errors.
- The rate limiter ran a request twice when the endpoint raised, and web users shared one limit.
- Answers failed on Postgres when the web app sent its trace ID.
- Migrations could not run, or be applied again after a downgrade.

---

## 0.2.0 — 2026-05-22

Observability, resilience, hybrid search, and eval infrastructure.

### Added
- **RAG feedback** — API endpoint for rating answers, with eval export CLI.
- **Tracing** — OpenTelemetry spans across RAG pipeline stages; `trace_id` on `rag_logs`.
- **Health probes** — `/health/live` and `/health/ready`.
- **Structured logging** — JSON logs with trace context and secret redaction.
- **Resilience** — Tenacity retries with exponential backoff and jitter on external calls.
- **Celery** — Task retries, dead-letter queue, parse/index time limits.
- **Degradation** — Graceful fallback when reranker or Redis cache fails.
- **Hybrid search** — Semantic + keyword retrieval with Reciprocal Rank Fusion (RRF).
- **Reranking** — Pluggable lexical and Cohere reranker stages.
- **Query rewrite** — Conversational follow-ups rewritten to standalone queries (cached).
- **Metadata filters** — Push doc category, mime, tags, date filters to Qdrant.
- **Refusal handling** — RAG refuses when retrieval relevance is below threshold.

### Fixed
- Tenant isolation: org-scoped Qdrant deletes, storage keys, semantic search hydration, foreign `doc_ids` in filters.

---

## 0.1.1 — 2026-05-21

Stabilization, eval harness, and isolation fixes.

### Added
- **RAG eval harness** — Offline corpus, golden set (15 Q&A pairs), CLI, baseline metrics.
- Makefile targets: `make eval`, `make backend-test`.

### Fixed
- **Multi-tenancy** — Org filter on semantic search DB hydration; Qdrant delete requires `org_id`; storage key org prefix enforced in Celery; strip foreign doc IDs from search/RAG filters.
- **Auth** — Revoke refresh tokens on password change.
- **API client** — Single in-flight token refresh (frontend).
- **Celery** — Correct ORM field names in document pipeline.
- **Documents** — Debounced search input; removed duplicate sync-process endpoint.
- **Events** — Track last-seen SSE status per document.
- **Organizations** — Correct 30-day window in dashboard stats.
- **Frontend** — Remove broken Ask AI tab and orphan chat components.

### Changed
- Repo cleanup: removed dead services, tightened `.gitignore`, dropped unused recharts dependency.

---

## 0.1.0 — 2025-12-06

Initial MVP.

### Added
- FastAPI backend with JWT auth, organizations, RBAC.
- Document upload (PDF, DOCX, PPTX, XLSX, TXT), Celery ingestion pipeline.
- Semantic search and RAG Q&A with citations.
- Next.js dashboard: documents, search, team, billing, settings.
- Docker Compose for Postgres, Redis, Qdrant, MinIO.
- pytest suite.
