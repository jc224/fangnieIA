"""Create one dummy approval for the demo tenant, to try the validation flow."""

import asyncio

from sqlalchemy import select

from app.config import get_settings
from app.core.approvals import request_approval
from app.db import global_session
from app.models import Tenant
from app.scripts.seed import TENANT_SLUG


async def create_demo_approval() -> None:
    if get_settings().app_env == "prod":
        raise RuntimeError("demo data must not be created in production")
    async with global_session() as db:
        tenant_id = await db.scalar(select(Tenant.id).where(Tenant.slug == TENANT_SLUG))
    if tenant_id is None:
        raise SystemExit("Run app.scripts.seed first.")
    await request_approval(
        tenant_id,
        agent="sales",
        action_type="send_follow_up",
        target_label="Mamadou Diallo",
        draft="Bonjour M. Diallo, souhaitez-vous une démonstration de FANGNI AI cette semaine ?",
    )


if __name__ == "__main__":
    asyncio.run(create_demo_approval())
    print("Demo approval created.")
