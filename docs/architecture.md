# Architecture

How the parts of DocNest fit together, and what happens on an upload and on a question.

## Overview

- **Next.js** serves the pages and proxies API calls, so tokens stay in httpOnly cookies.
- **FastAPI** handles requests, authentication, search and question answering.
- **Celery** workers parse, chunk, embed and index uploads. **Redis** is the queue, and also holds
  caches and rate-limit counters.
- **PostgreSQL** stores users, organizations, documents, chunks and logs, and does full-text search.
- **Qdrant** stores chunk vectors, each tagged with its `org_id`.
- **Object storage** holds the original files under `{org_id}/{doc_id}/…`: local disk by default, or
  any S3-compatible store.
- An **OpenAI-compatible API** provides embeddings and chat. It is optional.

```mermaid
flowchart TB
    subgraph clients [Clients]
        Browser[Browser / Next.js]
    end

    subgraph app [Application tier]
        FE[Next.js frontend]
        API[FastAPI backend]
        Worker[Celery workers]
    end

    subgraph data [Data tier]
        PG[(PostgreSQL)]
        Redis[(Redis)]
        Qdrant[(Qdrant)]
        S3[(Local disk / S3)]
    end

    subgraph external [External]
        LLM[OpenAI-compatible API]
    end

    Browser --> FE
    FE -->|REST / SSE proxy| API
    API --> PG
    API --> Redis
    API --> Qdrant
    API --> S3
    API --> LLM
    Worker --> PG
    Worker --> Redis
    Worker --> Qdrant
    Worker --> S3
    Worker --> LLM
```

## Repository layout

```
docnest/
├── backend/app/
│   ├── api/          # HTTP routes, auth deps, RBAC
│   ├── core/         # settings, DB, security, tracing
│   ├── models/       # SQLAlchemy ORM
│   ├── schemas/      # Pydantic request/response models
│   ├── services/     # Business logic (search, RAG, parsing, …)
│   └── tasks/        # Celery document pipeline
├── frontend/         # Next.js UI
├── backend/evals/    # RAG evaluation
└── docker-compose.yml  # Postgres, Redis and Qdrant for local use
```

## Document upload flow

Upload is **synchronous HTTP** for the file bytes; **processing is async** via Celery.

```mermaid
sequenceDiagram
    actor User
    participant FE as Frontend
    participant API as FastAPI
    participant S3 as Object storage
    participant PG as PostgreSQL
    participant Redis as Redis broker
    participant W as Celery worker

    User->>FE: Select file
    FE->>API: POST /organizations/{org_id}/documents (multipart)
    API->>API: Validate MIME, size, org membership
    API->>S3: PUT {org_id}/{doc_id}/filename
    API->>PG: INSERT document (status=uploaded)
    API->>Redis: enqueue parse_document_task
    API-->>FE: 201 + document record
    FE-->>User: Upload accepted

    Redis->>W: parse_document_task
    W->>S3: GET object (org-scoped key check)
    W->>W: Parse (PDF/DOCX/…)
    W->>PG: INSERT pages, UPDATE status=parsing/parsed
    W->>Redis: enqueue index_document_task

    Redis->>W: index_document_task
    W->>W: Chunk + dedupe
    W->>W: Embed in batches
    W->>Qdrant: Upsert vectors (payload.org_id)
    W->>PG: INSERT chunks, UPDATE status=indexed
    W-->>FE: SSE document status (optional)
```

**Key files:** `app/api/v1/documents.py`, `app/tasks/document_tasks.py`, `app/services/parsing.py`, `app/services/chunking.py`, `app/services/embeddings.py`, `app/services/qdrant.py`.

**Status progression:** `uploaded` → `parsing` → `parsed` → `indexing` → `indexed` (or `failed`).

## Query / RAG flow

Search and RAG share the **hybrid retrieval stack**. RAG adds query rewrite, context budgeting, LLM generation, and citation validation.

```mermaid
sequenceDiagram
    actor User
    participant API as FastAPI
    participant QR as Query rewrite
    participant Search as SearchService
    participant Emb as Embeddings
    participant QD as Qdrant
    participant PG as PostgreSQL
    participant RAG as RAGService
    participant LLM as Model API

    User->>API: POST …/rag/answer (or /stream)
    API->>API: Auth + org RBAC + rate limit
    API->>QR: Rewrite follow-up question (optional)
    QR->>LLM: temperature 0 (if history present)

    API->>Search: hybrid_search(org_id, rewritten_query)
    Search->>Emb: embed_text(query)
    Emb->>LLM: embeddings (skipped in local mode)
    par Semantic path
        Search->>QD: vector search + org_id filter
        QD-->>Search: chunk IDs + scores
    and Keyword path
        Search->>PG: full-text search (org scoped)
        PG-->>Search: chunk rows
    end
    Search->>Search: RRF fusion → load from PG → rerank
    Search-->>RAG: top-k SearchResultItems

    RAG->>RAG: Relevance threshold / refusal
    RAG->>RAG: Context budget + injection sanitize
    RAG->>LLM: JSON-mode completion (citations required)
    RAG->>RAG: Validate citations + output scan
    API->>PG: Log the query (not when streaming)
    API-->>User: Answer + citations (+ SSE tokens if streaming)
```

**Key files:** `app/api/v1/search.py`, `app/services/search.py`, `app/services/rag.py`, `app/services/query_rewrite.py`, `app/services/citations.py`.

## Running it

`docker compose up -d` starts Postgres, Redis and Qdrant. The API, the worker and the web app run on
the host; see the [quick start](../README.md#quick-start). The repository has no deployment setup.

Two health endpoints need no login:

| Endpoint | Meaning |
|---|---|
| `/health/live` | the process is running |
| `/health/ready` | Postgres, Redis and Qdrant are reachable |

`ENVIRONMENT=production` refuses to start with the development JWT secret or default S3 credentials.

## Observability

| Signal | Where |
|--------|-------|
| Structured logs | `app/core/logging.py` — JSON in prod, `trace_id` on every line |
| Traces | OpenTelemetry spans in RAG/search (`OTEL_ENABLED=true`) |
| Metrics | `GET /metrics` in Prometheus text format |
| Request correlation | `X-Trace-ID` / `X-Request-ID` response headers |

## Related docs

- [RAG pipeline stages and tuning](rag-pipeline.md)
- [Multi-tenancy guarantees](multi-tenancy.md)
- [Evaluation](evals.md)
