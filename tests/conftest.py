import os
import tempfile
from collections.abc import AsyncIterator, Awaitable, Callable
from uuid import UUID, uuid4

import pytest
from alembic import command
from alembic.config import Config
from cryptography.fernet import Fernet
from httpx import ASGITransport, AsyncClient

from app.config import Settings, get_settings
from app.core import security
from app.core.security import get_redis
from app.db import get_engine, global_session
from app.deps import CSRF_HEADER, SESSION_COOKIE
from app.main import create_app
from app.models import AppUser, Membership, Tenant

# Nothing is read from the local .env: it may be in live mode with real accounts.
Settings.model_config["env_file"] = None

TEST_DATABASES = {
    "DATABASE_URL": "postgresql+asyncpg://fangni_app:change_me@localhost:5433/fangni_test",
    "DATABASE_OWNER_URL": "postgresql+psycopg://fangni_owner:change_me@localhost:5433/fangni_test",
    "DATABASE_PLATFORM_URL": (
        "postgresql+asyncpg://fangni_platform:change_me@localhost:5433/fangni_test"
    ),
}
for name, url in TEST_DATABASES.items():
    os.environ[name] = os.getenv(f"TEST_{name}", url)
os.environ["REDIS_URL"] = os.getenv("TEST_REDIS_URL", "redis://localhost:6379/1")
os.environ["SECRET_KEY"] = "test-secret-key-with-enough-characters"
os.environ["APP_ENV"] = "dev"
os.environ["CONNECTORS_MODE"] = "fake"
# No real Claude call from the tests, whatever the local .env contains.
os.environ["ANTHROPIC_API_KEY"] = ""
os.environ["TOKEN_ENC_KEY"] = Fernet.generate_key().decode()
os.environ["APP_BASE_URL"] = "http://localhost:5173"
os.environ["META_APP_ID"] = "test-app-id"
os.environ["META_APP_SECRET"] = "test-app-secret"
os.environ["META_GRAPH_VERSION"] = "v27.0"
os.environ["META_WEBHOOK_VERIFY_TOKEN"] = "test-verify-token"
os.environ["TIKTOK_CLIENT_KEY"] = "test-client-key"
os.environ["TIKTOK_CLIENT_SECRET"] = "test-client-secret"
os.environ["META_LOGIN_CONFIG_ID"] = "test-config-id"
os.environ["DJOMY_API_KEY"] = "test-djomy-id"
os.environ["DJOMY_SECRET"] = "test-djomy-secret"
os.environ["DJOMY_BASE_URL"] = "https://sandbox-api.djomy.africa"
os.environ["SUBSCRIPTION_SUSPENSION"] = "false"
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="fangni-test-")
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
async def redis_database() -> AsyncIterator[None]:
    redis = get_redis(get_settings().redis_url)
    await redis.flushdb()
    yield
    await redis.aclose()
    get_redis.cache_clear()


@pytest.fixture
async def tenants(migrated_database: None, dispose_engines: None) -> tuple[UUID, UUID]:
    first, second = uuid4(), uuid4()
    async with get_engine(get_settings().database_url).begin() as connection:
        for tenant_id in (first, second):
            await connection.execute(
                Tenant.__table__.insert().values(id=tenant_id, name="Test", slug=str(tenant_id))
            )
    return first, second


@pytest.fixture
async def client(redis_database: None) -> AsyncIterator[AsyncClient]:
    transport = ASGITransport(app=create_app())
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client


LogIn = Callable[..., Awaitable[UUID]]


@pytest.fixture
def log_in_as(client: AsyncClient) -> LogIn:
    """Create a user and open its session, without going through the one-time code."""

    async def log_in(tenant_id: UUID, role: str = "owner", superadmin: bool = False) -> UUID:
        async with global_session() as db:
            user = AppUser(name=role, phone=f"+224{uuid4().int % 10**9:09d}")
            user.is_superadmin = superadmin
            db.add(user)
            await db.flush()
            db.add(Membership(tenant_id=tenant_id, user_id=user.id, role=role))
        token, session = await security.create_session(user.id, tenant_id)
        client.cookies.set(SESSION_COOKIE, token)
        client.headers[CSRF_HEADER] = session.csrf_token
        return user.id

    return log_in
