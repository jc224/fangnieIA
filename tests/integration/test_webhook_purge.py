from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from app.core.webhooks import purge_webhook_payloads
from app.db import platform_session
from app.models import WebhookEvent


@pytest.mark.usefixtures("migrated_database", "dispose_engines")
async def test_purge_removes_only_old_payloads() -> None:
    now = datetime.now(UTC)
    old, recent = (
        WebhookEvent(
            source="meta",
            idempotency_key=str(uuid4()),
            payload={"text": "Bonjour"},
            received_at=now - timedelta(days=age),
        )
        for age in (8, 6)
    )
    async with platform_session() as session:
        session.add_all([old, recent])

    await purge_webhook_payloads()

    async with platform_session() as session:
        purged = await session.get_one(WebhookEvent, old.id)
        kept = await session.get_one(WebhookEvent, recent.id)
    assert purged.payload is None
    assert kept.payload == {"text": "Bonjour"}
