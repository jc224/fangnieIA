import pytest
from sqlalchemy import func, select

from app.db import global_session
from app.models import Membership, Tenant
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
