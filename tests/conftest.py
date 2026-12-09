import os
from collections.abc import AsyncIterator
from uuid import UUID, uuid4

import pytest
from alembic import command
from alembic.config import Config

from app.config import get_settings
from app.db import get_engine
from app.models import Tenant

TEST_DATABASES = {
    "DATABASE_URL": "postgresql+asyncpg://fangni_app:change_me@localhost:5433/fangni_test",
    "DATABASE_OWNER_URL": "postgresql+psycopg://fangni_owner:change_me@localhost:5433/fangni_test",
    "DATABASE_PLATFORM_URL": (
        "postgresql+asyncpg://fangni_platform:change_me@localhost:5433/fangni_test"
    ),
}
for name, url in TEST_DATABASES.items():
    os.environ[name] = os.getenv(f"TEST_{name}", url)
get_settings.cache_clear()


@pytest.fixture(scope="session")
def alembic_config() -> Config:
    return Config("alembic.ini")


@pytest.fixture(scope="session")
def migrated_database(alembic_config: Config) -> None:
    command.downgrade(alembic_config, "base")
    command.upgrade(alembic_config, "head")


@pytest.fixture
async def dispose_engines() -> AsyncIterator[None]:
    """Pooled connections cannot outlive the event loop of their test."""
    yield
    settings = get_settings()
    for url in (settings.database_url, settings.database_platform_url):
        await get_engine(url).dispose()


@pytest.fixture
async def tenants(migrated_database: None, dispose_engines: None) -> tuple[UUID, UUID]:
    first, second = uuid4(), uuid4()
    async with get_engine(get_settings().database_url).begin() as connection:
        for tenant_id in (first, second):
            await connection.execute(
                Tenant.__table__.insert().values(id=tenant_id, name="Test", slug=str(tenant_id))
            )
    return first, second
