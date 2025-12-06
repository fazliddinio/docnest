"""Async database configuration with SQLAlchemy 2.0."""

from collections.abc import AsyncGenerator
from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase

from app.core.config import settings


class Base(DeclarativeBase):
    """Base class for all SQLAlchemy models."""

    pass


# Create async engine - use SQLite for dev if asyncpg unavailable
db_url = settings.database_url
if db_url.startswith("postgresql"):
    try:
        import asyncpg  # noqa
    except ImportError:
        import logging
        logging.warning("asyncpg not found, falling back to SQLite")
        # Fall back to SQLite for development
        db_url = "sqlite+aiosqlite:///./docnest.db"

engine = create_async_engine(
    db_url,
    echo=settings.debug,
    pool_pre_ping=True,
    **({"pool_size": settings.database_pool_size, "max_overflow": settings.database_max_overflow} if not db_url.startswith("sqlite") else {"connect_args": {"check_same_thread": False}})
)

# Create async session factory
async_session_maker = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autocommit=False,
    autoflush=False,
)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """Get async database session.
    
    Yields:
        AsyncSession: Database session for the request.
    """
    async with async_session_maker() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()


# Type alias for dependency injection
AsyncSessionDep = Annotated[AsyncSession, Depends(get_db)]
