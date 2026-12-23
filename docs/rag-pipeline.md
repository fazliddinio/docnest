# RAG Pipeline

How documents become searchable and how questions become cited answers, with the reason for each choice and the settings that change it. Defaults below are the ones in `app/core/config.py`; `backend/.env.example` overrides some of them so the app runs without an API key.

## Pipeline map

```mermaid
flowchart LR
    subgraph ingest [Ingestion — Celery]
        A[Upload] --> B[Parse]
        B --> C[Chunk]
        C --> D[Embed]
        D --> E[Qdrant upsert]
    end

    subgraph query [Query — synchronous API]
        F[Query rewrite] --> G[Hybrid retrieve]
        G --> H[RRF + rerank]
        H --> I[Context budget]
        I --> J[LLM generate]
        J --> K[Citation validate]
    end

    E -.-> G
```

---

## Stage 1: Upload and storage

**What happens:** API validates MIME type and size, writes object to storage, creates `documents` row, enqueues Celery parse task.

**Why:** Separating upload (fast HTTP) from processing (slow, retriable) keeps the API responsive and allows backoff/retry on failures.

**Tune:**

| Setting | Default | Purpose |
|---------|---------|---------|
| `MAX_FILE_SIZE_MB` | 100 | Hard upload cap |
| `ALLOWED_MIME_TYPES` | pdf, docx, pptx, xlsx, txt | Parser availability |
| `STORAGE_TYPE` | `local` | Local disk, or `s3` for any S3-compatible store |

**Verify:**

```bash
curl -F "file=@backend/evals/corpus/security_policy.txt" \
  -H "Authorization: Bearer $TOKEN" \
  http://localhost:8000/api/v1/organizations/$ORG_ID/documents
```

---

## Stage 2: Parse

**What happens:** `ParserFactory` selects parser by MIME type. Each parser returns `ParsedPage` list with text + structural metadata (headings, slide titles, sheet names). Text runs through **injection sanitization** (zero-width chars, known injection phrases).

**Supported parsers** (`app/services/parsing.py`):

| MIME | Parser |
|------|--------|
| `application/pdf` | `PDFParser` (pdfplumber + pypdf fallback) |
| DOCX / PPTX / XLSX | Format-specific parsers |
| `text/plain` | `TextParser` |

**Why pdfplumber + pypdf:** pdfplumber preserves layout/tables; pypdf is fallback for simple PDFs. DOCX uses heading styles for structural chunk boundaries.

**Tune:**

| Setting | Default | Purpose |
|---------|---------|---------|
| `INGESTION_MAX_PDF_PAGES` | 500 | Backpressure on huge PDFs |
| `INGESTION_MAX_XLSX_ROWS_PER_SHEET` | 5000 | Spreadsheet cap |
| `INGESTION_PDF_MIN_TEXT_CHARS` | 30 | Flag `needs_ocr` when page is image-only |
| `INJECTION_STRIP_HIDDEN_TEXT` | true | Drop hidden DOCX runs |

---

## Stage 3: Chunk

**What happens:** `ChunkingService` splits pages using **structure first** (headings, slides, sheets), then token-based splitting with overlap.

**Why structural-first:** Keeps sections intact for citations (“Section 3.2” stays in one chunk). Token targets align with embedding model context and RAG budget.

**Defaults (tiktoken `cl100k_base`):**

| Setting | Default |
|---------|---------|
| `CHUNK_TARGET_SIZE_TOKENS` | 800 |
| `CHUNK_MAX_SIZE_TOKENS` | 1000 |
| `CHUNK_OVERLAP_TOKENS` | 200 |
| `CHUNK_MIN_SIZE_TOKENS` | 100 |

**Tune:** Lower target → more granular citations, higher embedding cost. Higher overlap → better recall across chunk boundaries, more storage.

**Test chunking in isolation:**

```bash
cd backend && uv run pytest tests/unit/test_chunking_structural.py -q
```

---

## Stage 4: Embed

**What happens:** Chunk texts are sent in batches to **`text-embedding-3-large`** (3072 dims). With `EMBEDDING_PROVIDER=local` they become hashed bag-of-words vectors instead: free and offline, but they match words, not meaning. Results cached in Redis (`embedding:{model}:{sha256}`).

**Why a cache:** identical chunk text is not embedded twice when a document is reindexed.

**Tune:**

| Setting | Default |
|---------|---------|
| `OPENAI_EMBEDDING_MODEL` | `text-embedding-3-large` |
| `OPENAI_EMBEDDING_DIMENSIONS` | 3072 |
| `EMBEDDING_BATCH_SIZE` | 100 |
| `EMBEDDING_CACHE_TTL_SECONDS` | 30 days |

**Cost:** `text-embedding-3-small` with fewer dimensions is cheaper. After changing the provider, model or dimensions, use a new `QDRANT_COLLECTION_NAME` and reindex everything.

---

## Stage 5: Index (Qdrant)

**What happens:** Vectors upserted to collection `docnest_embeddings_v1` with payload: `org_id`, `doc_id`, `chunk_id`, metadata filters (category, mime, tags, dates).

**Why payload filters:** Push tenant + metadata constraints to Qdrant instead of over-fetching and filtering in Python.

---

## Stage 6: Query rewrite (RAG only)

**What happens:** If `conversation_history` is present, `QueryRewriteService` calls the model in `QUERY_REWRITE_MODEL` at temperature 0 to produce a standalone retrieval query. In-memory cache keyed by `(question, history)`.

**Why:** Follow-ups like “What about Q3?” fail retrieval without context. Rewrite is cheaper than stuffing full history into every embedding call.

**Skip when:** No history → original question used unchanged.

**Tune:** `QUERY_REWRITE_MODEL`, `QUERY_REWRITE_CACHE_ENABLED`.

---

## Stage 7: Hybrid retrieval

**What happens:**

1. **Semantic:** embed query → Qdrant ANN with `org_id` filter.
2. **Keyword:** PostgreSQL full-text search on `document_chunks` (org scoped).
3. **RRF:** `reciprocal_rank_fusion` merges ranked lists (`SEARCH_RRF_K=60`).
4. **Load:** Fetch chunk and document rows from Postgres, **filtering by `org_id`** again.
5. **Rerank:** `lexical` (default), `cohere`, or `none`.

**Why hybrid:** Semantic search misses exact IDs and names; keyword search misses paraphrases. RRF only uses ranks, so the two scores never need to be calibrated against each other.

**Lexical reranker:** the score is the better of "share of query terms found in the chunk" and the vector similarity (both 0 to 1), plus small bonuses for adjacent terms and a section heading. That keeps it on the same scale as `RAG_MIN_RELEVANCE_SCORE`. `cohere` needs `COHERE_API_KEY`; if the reranker fails, the fused order is used.

**If something is down:** without Qdrant or embeddings, search uses keywords only.

**Known limit:** the keyword query uses `plainto_tsquery('english', …)`, which requires every term to match. Long questions therefore rely mostly on the vector side.

**Tune:**

| Setting | Default | Effect |
|---------|---------|--------|
| `SEARCH_RETRIEVE_LIMIT` | 40 | Candidates before rerank |
| `SEARCH_RERANK_OUTPUT_K` | 8 | Chunks passed to RAG |
| `SEARCH_RERANKER` | `lexical` | `none` / `lexical` / `cohere` |
| `SEARCH_SEMANTIC_SCORE_THRESHOLD` | 0.0 | Qdrant score cutoff |

**Semantic cache (optional):** `SEMANTIC_SEARCH_CACHE_ENABLED=true` caches near-duplicate queries (cosine ≥ 0.95).

---

## Stage 8: RAG generation

**What happens:**

1. Check top retrieval score vs `RAG_MIN_RELEVANCE_SCORE` → **refusal** if below threshold.
2. `ContextBudgeter` packs chunks into token budget (`RAG_CONTEXT_TOKEN_BUDGET=8000`).
3. Chunks wrapped in sentinel boundaries; injection-sanitized.
4. The model is called in **JSON mode**, and the reply is validated against `RAGGenerationOutput` (answer and citations).
5. `validate_citations()` ensures every `[doc_id:chunk_id]` inline marker maps to retrieved sources.
6. `scan_llm_output()` blocks exfil patterns / disallowed URLs.
7. Up to `RAG_MAX_GENERATION_RETRIES` (default 2) on validation failure.

**Why:** JSON mode makes the reply checkable, and validation rejects citations to passages that were not retrieved. It does not prove that a cited passage supports the sentence. Refusal avoids answering when retrieval is weak.

**Without `OPENAI_API_KEY`** steps 4 to 7 are skipped: the answer is a quote of up to three top passages with their citations.

**Models:**

| Use | Default |
|-----|---------|
| Chat / RAG | `gpt-4-turbo` |
| Query rewrite | `gpt-4-turbo` |
| Embeddings | `text-embedding-3-large` |

**Alternative provider:** Set `OPENAI_BASE_URL=https://openrouter.ai/api/v1` and model names accordingly.

**Tune:**

| Setting | Default |
|---------|---------|
| `OPENAI_CHAT_MODEL` | `gpt-4-turbo` |
| `RAG_CONTEXT_TOKEN_BUDGET` | 8000 |
| `RAG_OUTPUT_TOKEN_RESERVE` | 500 |
| `RAG_MIN_RELEVANCE_SCORE` | 0.35 |
| `RAG_RESPONSE_CACHE_ENABLED` | true (1h TTL) |

**Streaming:** `POST …/rag/answer/stream` emits SSE events: `metadata` → `token` chunks → `done` with citations. The full answer is generated and validated first, then sent in pieces.

---

## Stage 9: Logging and feedback

`POST …/rag/answer` writes a `rag_logs` row with the trace ID, token counts and latency. The streaming
endpoint does not. `POST …/rag/feedback` stores a rating for a logged answer (the web app has no
buttons for it yet), and `evals/export_feedback.py` turns low-rated answers into draft eval questions.

---

## Changing something

Run `make eval` before and after, change one setting at a time, and compare the two reports.
See [evals.md](evals.md).

---

## Related

- [Architecture diagrams](architecture.md)
- [Prompt injection details](security/prompt-injection.md)
- [Multi-tenancy](multi-tenancy.md)
