from datetime import timedelta

from sqlalchemy import func, update

from app.db import platform_session
from app.models import WebhookEvent

PAYLOAD_RETENTION = timedelta(days=7)


async def purge_webhook_payloads() -> None:
    async with platform_session() as session:
        await session.execute(
            update(WebhookEvent)
            .where(
                WebhookEvent.received_at < func.now() - PAYLOAD_RETENTION,
                WebhookEvent.payload.is_not(None),
            )
            .values(payload=None)
        )
