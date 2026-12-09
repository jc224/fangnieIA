from collections.abc import AsyncIterator
from decimal import Decimal
from uuid import UUID

import pytest
from fastapi import Depends
from httpx import ASGITransport, AsyncClient

from app.core import costs
from app.db import tenant_session
from app.deps import require_owner
from app.main import create_app
from tests.conftest import LogIn


@pytest.fixture
async def client(redis_database: None) -> AsyncIterator[AsyncClient]:
    """No real route is reserved to owners yet, so the test declares one."""
    app = create_app()
    app.add_api_route("/owner-only", lambda: {}, dependencies=[Depends(require_owner)])
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        yield client


@pytest.mark.parametrize(("role", "status"), [("member", 403), ("owner", 200)])
async def test_owner_route(
    client: AsyncClient, tenants: tuple[UUID, UUID], log_in_as: LogIn, role: str, status: int
) -> None:
    await log_in_as(tenants[0], role)

    assert (await client.get("/owner-only")).status_code == status


async def test_costs_are_reserved_to_the_super_admin(
    client: AsyncClient, tenants: tuple[UUID, UUID], log_in_as: LogIn
) -> None:
    await log_in_as(tenants[0], "owner")
    assert (await client.get("/api/v1/admin/costs")).status_code == 403

    async with tenant_session(tenants[1]) as db:
        await costs.add_usage(db, tenants[1], "sales", "claude-haiku-5-5", Decimal(4))
    await log_in_as(tenants[0], "owner", superadmin=True)
    report = {t["tenant_id"]: t for t in (await client.get("/api/v1/admin/costs")).json()}

    assert report[str(tenants[0])]["month_usd"] == 0
    other = report[str(tenants[1])]
    assert (other["today_usd"], other["month_usd"], other["alert"]) == (4, 4, True)
    assert other["by_agent"] == [{"label": "sales", "today_usd": 4, "month_usd": 4}]
