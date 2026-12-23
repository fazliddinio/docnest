# DocNest backend

FastAPI application, Celery worker, database migrations and RAG evaluation. Setup is described in the
[main README](../README.md).

```
app/
├── api/         routes, authentication and role checks
├── core/        settings, database, security, logging, tracing
├── middleware/  rate limiting, cost metrics
├── models/      SQLAlchemy models
├── schemas/     request and response models
├── services/    parsing, chunking, search, RAG, storage
└── tasks/       Celery ingestion pipeline
alembic/         migrations
evals/           RAG evaluation
tests/
```

Run from this folder:

```bash
uv sync
uv run pytest -q                                   # no services needed
uv run ruff check . && uv run mypy app
uv run alembic upgrade head
uv run alembic revision --autogenerate -m "..."    # after changing a model
```

Interactive API documentation is at http://localhost:8000/docs while the API is running.
