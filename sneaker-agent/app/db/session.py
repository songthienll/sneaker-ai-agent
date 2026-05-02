"""
Database session management — async SQLAlchemy 2.0 style.

Pattern: single engine per process, one session per request.
- `engine` is a module-level singleton
- `get_session()` is an async context manager: `async with get_session() as s: ...`
- `init_db()` creates all tables (call once at app startup)

Why async?
- FastAPI is async-native
- aiosqlite handles SQLite without blocking the event loop
- Same code works on PostgreSQL via asyncpg → just change DATABASE_URL
"""
from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from loguru import logger
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.config.settings import get_settings
from app.db.models import Base

settings = get_settings()


# ---- Engine setup ----

# Make sure the data dir exists for SQLite
if "sqlite" in settings.database_url:
    db_path = settings.database_url.split("///")[-1]
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)

engine = create_async_engine(
    settings.database_url,
    echo=False,  # set to True for SQL debugging
    future=True,
    # SQLite-specific: better concurrency in dev
    connect_args={"check_same_thread": False} if "sqlite" in settings.database_url else {},
)

SessionLocal = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False,
)


# ---- Public API ----


async def init_db() -> None:
    """Create all tables. Idempotent — safe to call on every startup."""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    logger.info(f"Database initialized at {settings.database_url}")


async def drop_all() -> None:
    """Drop all tables. ONLY use in tests / dev reset."""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    logger.warning("All tables dropped")


@asynccontextmanager
async def get_session() -> AsyncIterator[AsyncSession]:
    """Get a session as an async context manager.

    Usage:
        async with get_session() as session:
            result = await session.execute(...)
    """
    async with SessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()
