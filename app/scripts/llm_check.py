"""One real, tiny LLM call for the demo tenant, to check the key and the cost journal."""

import asyncio

from sqlalchemy import select

from app.core import llm
from app.db import global_session
from app.models import Tenant
from app.scripts.seed import TENANT_SLUG


async def check_llm() -> str:
    async with global_session() as db:
        tenant_id = await db.scalar(select(Tenant.id).where(Tenant.slug == TENANT_SLUG))
    if tenant_id is None:
        raise SystemExit("Run app.scripts.seed first.")
    return await llm.complete(
        tenant_id,
        agent="tracking",
        purpose="llm_check",
        system="Tu es l'assistant FANGNI AI. Réponds en une phrase courte, en français.",
        messages=[{"role": "user", "content": "Dis bonjour."}],
    )


if __name__ == "__main__":
    print(asyncio.run(check_llm()))
