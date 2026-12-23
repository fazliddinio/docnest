.PHONY: setup infra api worker web check test lint eval eval-live

setup: ## install dependencies and create the tables (needs `make infra` first)
	cd backend && uv sync && uv run alembic upgrade head
	cd frontend && npm ci
	git config core.hooksPath .githooks

infra: ## Postgres, Redis and Qdrant
	docker compose up -d

api:
	cd backend && uv run uvicorn app.main:app --reload --port 8000

worker:
	cd backend && uv run celery -A app.celery_app worker --loglevel=info

web:
	cd frontend && npm run dev

check: ## lint, types, tests and offline eval in one go; also runs before each push
	@scripts/check.sh

test: ## no Docker, network or API key needed
	cd backend && uv run pytest -q
	cd frontend && npm test

lint:
	cd backend && uv run ruff check . && uv run ruff format --check . && uv run mypy app
	cd frontend && npm run lint && npm run type-check

eval: ## RAG evaluation without a language model
	cd backend && uv run python -m evals --offline

eval-live: ## RAG evaluation with the configured models (costs money)
	cd backend && uv run python -m evals --live
