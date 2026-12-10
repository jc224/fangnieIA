"""Receive a WhatsApp message for the demo tenant, while WhatsApp is not connected.

uv run python -m app.scripts.simulate_whatsapp +224620000099 "Mariama" "C'est combien ?"
"""

import asyncio
import sys

from sqlalchemy import select

from app.config import get_settings
from app.core.inbound import receive_whatsapp
from app.db import global_session
from app.models import Tenant
from app.scripts.seed import TENANT_SLUG


async def simulate(phone: str, name: str, text: str) -> None:
    settings = get_settings()
    if settings.app_env == "prod" or settings.connectors_mode != "fake":
        raise SystemExit("Only with CONNECTORS_MODE=fake, outside production.")
    async with global_session() as db:
        tenant_id = await db.scalar(select(Tenant.id).where(Tenant.slug == TENANT_SLUG))
    if tenant_id is None:
        raise SystemExit("Run app.scripts.seed first.")
    await receive_whatsapp(tenant_id, phone, name, text)


if __name__ == "__main__":
    if len(sys.argv) != 4:
        raise SystemExit(__doc__)
    asyncio.run(simulate(*sys.argv[1:]))
    print("Message received; the worker processes it.")
