# DocNest Backend

Enterprise Document Intelligence & RAG Platform - Backend API

## Tech Stack

- **Python 3.11+**
- **FastAPI** - Web framework
- **SQLAlchemy 2.0** - ORM with async support
- **Alembic** - Database migrations
- **Celery** - Background task processing
- **PostgreSQL** - Primary database
- **Redis** - Cache and task broker
- **Qdrant** - Vector database
- **MinIO/S3** - Object storage

## Quick Start

### 1. Start Infrastructure

```bash
# From project root
docker-compose up -d
```

### 2. Install Dependencies

```bash
cd backend
pip install poetry
poetry install
```

### 3. Configure Environment

```bash
cp .env.example .env
# Edit .env and add your OpenAI API key
```

### 4. Run Migrations

```bash
# Generate initial migration
poetry run alembic revision --autogenerate -m "Initial schema"

# Apply migrations
poetry run alembic upgrade head
```

### 5. Start the Server

```bash
poetry run uvicorn app.main:app --reload
```

### 6. Access API Docs

Open http://localhost:8000/docs for interactive API documentation.

## Project Structure

```
backend/
├── app/
│   ├── api/           # API endpoints
│   │   ├── deps.py    # Dependencies (auth, RBAC)
│   │   └── v1/        # API version 1
│   ├── core/          # Core configuration
│   │   ├── config.py  # Settings
│   │   ├── database.py # DB connection
│   │   └── security.py # JWT, password hashing
│   ├── models/        # SQLAlchemy models
│   ├── schemas/       # Pydantic schemas
│   ├── services/      # Business logic
│   ├── tasks/         # Celery tasks
│   └── main.py        # FastAPI app
├── alembic/           # Database migrations
├── tests/             # Test suite
└── pyproject.toml     # Dependencies
```

## API Endpoints

- `POST /api/v1/auth/register` - User registration
- `POST /api/v1/auth/login` - User login
- `GET /api/v1/auth/me` - Current user info
- `GET /api/v1/organizations` - List organizations
- `POST /api/v1/organizations/{org_id}/documents` - Upload document
- `POST /api/v1/organizations/{org_id}/search` - Search documents
- `POST /api/v1/organizations/{org_id}/rag/answer` - RAG Q&A

## Development

### Run Tests

```bash
poetry run pytest
```

### Type Checking

```bash
poetry run mypy app
```

### Linting

```bash
poetry run ruff check app
```
