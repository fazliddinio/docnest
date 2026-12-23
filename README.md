# DocNest

Upload documents, search them, and ask questions that are answered with citations. DocNest is a
multi-tenant RAG (retrieval-augmented generation) application: a FastAPI backend, a Celery ingestion
pipeline, and a Next.js web app.

![The Ask page: a question answered with a quoted passage and a link to its source](docs/images/ask.webp)

*Running without an API key, so the answer is a quoted passage. With a model configured, the answer is
written by the model and cites its sources in the same way.*

It is a learning project. I built it to work through the parts of RAG that a short demo skips:
keeping tenants apart, refusing to answer when the documents have nothing to say, checking citations,
surviving failed dependencies, and measuring whether a change made things better.

## What is interesting here

- **Hybrid search.** Qdrant finds passages by meaning, Postgres full-text search finds exact terms,
  and Reciprocal Rank Fusion merges the two lists before a reranker orders the result.
- **Checked citations.** The model must cite passage IDs. Any citation that was not in the retrieved
  set is rejected and the model is asked again.
- **Refusal.** Below a relevance threshold the app says it does not know, without calling the model.
- **Tenant isolation in every layer.** SQL queries, vector filters and storage keys all carry the
  organization ID, with tests that try to cross the boundary.
- **Prompt-injection defences.** Document text is treated as untrusted input, from parsing to the
  final output check. The [threat model](docs/security/prompt-injection.md) also lists what gets through.
- **Failure handling.** Ingestion retries with backoff and then dead-letters. If Qdrant, Redis or the
  reranker is down, search degrades instead of failing.
- **Evaluation.** The eval runs the real pipeline on 20 questions with known answers.

## Architecture

```mermaid
flowchart LR
    Browser --> Web["Next.js<br/>pages + auth proxy"]
    Web -->|"REST, SSE"| API[FastAPI]
    API -->|enqueue| Redis[("Redis<br/>queue, cache, rate limits")]
    Redis --> Worker[Celery worker]
    API --> PG[("Postgres<br/>data + full-text search")]
    API --> Qdrant[("Qdrant<br/>vectors")]
    API --> Files[("Files<br/>local disk or S3")]
    Worker --> PG
    Worker --> Qdrant
    Worker --> Files
    API -.->|optional| LLM["OpenAI-compatible API"]
    Worker -.->|optional| LLM
```

**Ingestion:** upload → parse (PDF, DOCX, PPTX, XLSX, TXT) → split into chunks → embed → index.

**Question:** rewrite follow-ups → vector + full-text search → fuse → rerank → refuse or fit the best
passages into the token budget → generate → validate citations → scan the output.

More detail: [architecture](docs/architecture.md) and [RAG pipeline](docs/rag-pipeline.md).

## Quick start

You need Docker, [uv](https://docs.astral.sh/uv/) and Node.js 20 or newer. No API key is required.

```bash
git clone https://github.com/fazliddinio/docnest.git
cd docnest
cp backend/.env.example backend/.env
cp frontend/.env.example frontend/.env.local

make infra    # Postgres, Redis and Qdrant in Docker
make setup    # dependencies and database tables
```

Then run each of these in its own terminal:

```bash
make api      # http://localhost:8000/docs
make worker   # processes uploaded documents
make web      # http://localhost:3000
```

Register, upload a file (there are samples in `backend/evals/corpus/`), wait until its status is
"indexed", and ask something about it.

**Without an API key** the app runs in a reduced mode: embeddings are a hashed bag of words, which
matches words rather than meaning, and an "answer" is a quote of the most relevant passages. To use real
models, set `OPENAI_API_KEY` and `EMBEDDING_PROVIDER=openai` in `backend/.env`, and upload your
documents again. Any OpenAI-compatible API works; the example file shows Groq.

## Evaluation

```bash
make eval        # offline: free, repeatable, about a second
make eval-live   # with the configured models; costs money
```

Published baseline ([full report](backend/evals/results/offline_baseline/report.md)):

| Offline run, **no language model** | Result |
|---|---|
| Answerable questions passed | 17 / 17 |
| Unanswerable questions refused | 0 / 3 |
| Total | 17 / 20 |

How to read this:

- It checks parsing, chunking, retrieval and citations. It says **nothing about the quality of
  generated answers**, because nothing is generated.
- The corpus is nine short synthetic files, so finding the right file is easy. 17/17 means "nothing
  is broken", not "retrieval is solved".
- The three failures are real. The questions share many words with the documents but have no answer in
  them, and a relevance threshold cannot tell the difference. That step needs a language model.
- I have not published a live run yet.

See [docs/evals.md](docs/evals.md) for the scoring rules and how to add questions.

## Design decisions

| Decision | Why | Cost |
|---|---|---|
| Two search engines, merged by rank | Vectors miss codes and names; keywords miss paraphrases. Rank fusion needs no score calibration. | Two indexes to keep in step |
| Lexical reranker by default | No model, no API call, easy to explain | Weaker than a cross-encoder; Cohere is available as an option |
| Validate the whole answer before showing it | An unchecked citation is worse than a slower answer | The "stream" is a finished answer sent in pieces |
| Celery instead of in-process tasks | Retries, time limits and a dead-letter queue | One more process to run |
| Tokens stay in httpOnly cookies behind a Next.js proxy | Browser scripts cannot read them | An extra hop, and CSRF protection is needed |
| Postgres full-text search, not Elasticsearch | One less service | Simpler ranking than BM25 |

## Tests

```bash
make check
```

This runs the linters, type checks, both test suites and the offline evaluation. `make setup` also
installs it as a Git hook, so it runs before every push. `make test` and `make lint` run the parts.

The backend tests need no Docker, network or API key: they use SQLite, an in-memory Qdrant and a fake
Redis, and network sockets are blocked. Two tests cover Postgres-only behaviour. `make check` runs them
on a temporary database if Postgres is installed, and skips them if it is not.

## Limitations

- Refusal is only as good as its threshold when no language model is configured (see above).
- Scanned PDFs are detected but not read; there is no OCR.
- File types are checked by the declared MIME type only, and uploads are not scanned for malware.
- Full-text search uses the English dictionary and requires every keyword in the query to match.
- Plans are display only. There is no billing, and plan limits are not enforced.
- Answer feedback exists in the API but has no buttons in the web app.
- There is no deployment setup. The compose file is for local development.

## Documentation

- [Architecture](docs/architecture.md)
- [RAG pipeline and settings](docs/rag-pipeline.md)
- [Evaluation](docs/evals.md)
- [Multi-tenancy](docs/multi-tenancy.md)
- [Security](docs/security.md) and [prompt injection](docs/security/prompt-injection.md)
- [Changelog](CHANGELOG.md)

## License

[MIT](LICENSE)
