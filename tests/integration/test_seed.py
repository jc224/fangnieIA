import pytest
from sqlalchemy import delete, func, select

from app.db import global_session, tenant_session
from app.models import Membership, Product, Tenant
from app.scripts.seed import TENANT_SLUG, seed


@pytest.mark.usefixtures("migrated_database", "dispose_engines")
async def test_seed_creates_an_owner_and_a_member_once() -> None:
    await seed()

    assert await seed() is False
    async with global_session() as db:
        roles = await db.scalars(
            select(Membership.role).join(Tenant).where(Tenant.slug == TENANT_SLUG)
        )
        assert sorted(roles) == ["member", "owner"]
        assert await db.scalar(select(func.count()).where(Tenant.slug == TENANT_SLUG)) == 1


@pytest.mark.usefixtures("migrated_database", "dispose_engines")
async def test_seed_completes_a_demo_tenant_without_catalog() -> None:
    await seed()
    async with global_session() as db:
        tenant_id = await db.scalar(select(Tenant.id).where(Tenant.slug == TENANT_SLUG))
    async with tenant_session(tenant_id) as db:
        await db.execute(delete(Product))

    assert await seed() is False

    async with tenant_session(tenant_id) as db:
        assert await db.scalar(select(func.count()).select_from(Product)) == 9
