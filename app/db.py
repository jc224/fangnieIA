from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from functools import lru_cache
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, create_async_engine

from app.config import get_settings


@lru_cache
def get_engine(url: str) -> AsyncEngine:
    # Query parameters hold personal data: they must not appear in error messages.
    return create_async_engine(url, pool_pre_ping=True, hide_parameters=True)


@asynccontextmanager
async def _transaction(url: str) -> AsyncIterator[AsyncSession]:
    async with AsyncSession(get_engine(url), expire_on_commit=False) as session, session.begin():
        yield session


@asynccontextmanager
async def tenant_session(tenant_id: UUID) -> AsyncIterator[AsyncSession]:
    async with _transaction(get_settings().database_url) as session:
        await session.execute(
            text("SELECT set_config('app.tenant_id', :tenant_id, true)"),
            {"tenant_id": str(tenant_id)},
        )
        yield session


@asynccontextmanager
async def global_session() -> AsyncIterator[AsyncSession]:
    """No tenant set: only the global tables are visible, RLS tables stay empty."""
    async with _transaction(get_settings().database_url) as session:
        yield session


@asynccontextmanager
async def platform_session() -> AsyncIterator[AsyncSession]:
    """Bypasses RLS: only for super-admin routes, webhooks and the payload purge."""
    async with _transaction(get_settings().database_platform_url) as session:
        yield session
