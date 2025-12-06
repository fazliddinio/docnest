# DocNest - Document Intelligence Platform

[![CI/CD](https://github.com/YOUR_USERNAME/docnest/actions/workflows/ci.yml/badge.svg)](https://github.com/YOUR_USERNAME/docnest/actions/workflows/ci.yml)

Enterprise-grade, multi-tenant Document Intelligence & RAG Platform.

## Features

- **📄 Multi-Format Documents** - PDF, DOCX, PPTX, XLSX, TXT support
- **🔍 Semantic Search** - AI-powered hybrid search combining vector and keyword search
- **💬 RAG Q&A** - Ask questions and get answers with source citations
- **🔐 Enterprise Security** - Multi-tenant isolation, RBAC, audit logs
- **👥 Team Collaboration** - Invite members with role-based access
- **📊 Usage Tracking** - Monitor document and query usage

## Architecture

```
┌─────────────┐     ┌─────────────┐     ┌─────────────┐
│   Next.js   │────▶│   FastAPI   │────▶│  PostgreSQL │
│   Frontend  │     │   Backend   │     │   Database  │
└─────────────┘     └──────┬──────┘     └─────────────┘
                          │
              ┌───────────┼───────────┐
              │           │           │
        ┌─────▼─────┐ ┌───▼───┐ ┌─────▼─────┐
        │   Qdrant  │ │ Redis │ │   MinIO   │
        │  Vectors  │ │ Cache │ │  Storage  │
        └───────────┘ └───────┘ └───────────┘
```

## Quick Start

### Prerequisites

- Docker & Docker Compose
- Python 3.11+
- Node.js 20+
- OpenAI API key

### 1. Clone Repository

```bash
git clone https://github.com/YOUR_USERNAME/docnest.git
cd docnest
```

### 2. Start Infrastructure

```bash
docker-compose up -d
```

This starts PostgreSQL, Redis, Qdrant, and MinIO.

### 3. Backend Setup

```bash
cd backend

# Install dependencies
pip install poetry
poetry install

# Configure environment
cp .env.example .env
# Edit .env and add your OpenAI API key

# Run migrations
poetry run alembic upgrade head

# Start server
poetry run uvicorn app.main:app --reload
```

Backend API: http://localhost:8000/docs

### 4. Frontend Setup

```bash
cd frontend

# Install dependencies
npm install

# Configure environment
cp .env.example .env.local

# Start dev server
npm run dev
```

Frontend: http://localhost:3000

## Project Structure

```
docnest/
├── backend/              # FastAPI backend
│   ├── app/
│   │   ├── api/          # API endpoints
│   │   ├── core/         # Config, security
│   │   ├── models/       # SQLAlchemy models
│   │   ├── schemas/      # Pydantic schemas
│   │   ├── services/     # Business logic
│   │   └── tasks/        # Celery tasks
│   ├── alembic/          # Migrations
│   └── tests/            # Python tests
│
├── frontend/             # Next.js frontend
│   ├── app/              # Pages (App Router)
│   ├── components/       # React components
│   └── lib/              # Utilities
│
└── docker-compose.yml    # Local infrastructure
```

## API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/api/v1/auth/register` | User registration |
| POST | `/api/v1/auth/login` | User login |
| GET | `/api/v1/auth/me` | Current user |
| GET | `/api/v1/organizations` | List orgs |
| POST | `/api/v1/organizations/{id}/documents` | Upload doc |
| GET | `/api/v1/organizations/{id}/documents` | List docs |
| POST | `/api/v1/organizations/{id}/search` | Search docs |
| POST | `/api/v1/organizations/{id}/rag/answer` | RAG Q&A |

## Environment Variables

### Backend (`.env`)

| Variable | Description |
|----------|-------------|
| `DATABASE_URL` | PostgreSQL connection string |
| `REDIS_URL` | Redis connection string |
| `QDRANT_URL` | Qdrant vector DB URL |
| `OPENAI_API_KEY` | OpenAI API key |
| `JWT_SECRET_KEY` | JWT signing key |
| `S3_ENDPOINT` | MinIO/S3 endpoint |

### Frontend (`.env.local`)

| Variable | Description |
|----------|-------------|
| `NEXT_PUBLIC_API_URL` | Backend API URL |

## Development

### Run Tests

```bash
# Backend tests
cd backend && poetry run pytest

# Frontend lint
cd frontend && npm run lint
```

### Database Migrations

```bash
# Create migration
poetry run alembic revision --autogenerate -m "Description"

# Apply migrations
poetry run alembic upgrade head
```

### Start Celery Worker

```bash
cd backend
poetry run celery -A app.celery_app worker --loglevel=info
```

## License

MIT License
