"""Incoming platform events: stored once, processed by the worker, then purged."""

import hashlib
import json
from datetime import timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert

from app.core import inbound
from app.core.queue import enqueue
from app.db import platform_session
from app.models import SocialAccount, WebhookEvent

PAYLOAD_RETENTION = timedelta(days=7)


async def _store_meta_entry(kind: str, entry: Any) -> UUID | None:
    """Return the id to process, or None for a delivery already processed."""
    payload = {"object": kind, "entry": entry}
    canonical = json.dumps(payload, sort_keys=True)
    key = f"meta:{hashlib.sha256(canonical.encode()).hexdigest()}"
    async with platform_session() as session:
        await session.execute(
            insert(WebhookEvent)
            .values(source="meta", idempotency_key=key, payload=payload)
            .on_conflict_do_nothing(index_elements=["idempotency_key"])
        )
        event_id: UUID | None = await session.scalar(
            select(WebhookEvent.id).where(
                WebhookEvent.idempotency_key == key, WebhookEvent.processed_at.is_(None)
            )
        )
    return event_id


async def receive_meta_entries(kind: str, entries: list[Any]) -> None:
    """One row per entry: a single delivery can mix the pages of several tenants."""
    for entry in entries:
        event_id = await _store_meta_entry(kind, entry)
        # Queued again if a previous delivery was stored but not processed.
        if event_id is not None:
            await enqueue("process_webhook_task", event_id)


async def process_webhook_event(event_id: UUID) -> None:
    """Give the event to the tenant owning the page and read what people wrote."""
    async with platform_session() as session:
        event = await session.scalar(
            select(WebhookEvent)
            .where(WebhookEvent.id == event_id, WebhookEvent.processed_at.is_(None))
            .with_for_update()
        )
        if event is None or event.payload is None:
            return
        entry = event.payload["entry"]
        page_id = entry.get("id") if isinstance(entry, dict) else None
        event.tenant_id = await session.scalar(
            select(SocialAccount.tenant_id).where(
                SocialAccount.platform == "facebook", SocialAccount.external_id == str(page_id)
            )
        )
        if event.tenant_id:
            # Before marking the event: a failure here leaves it to be processed again.
            await inbound.ingest(event.tenant_id, str(page_id), entry)
        event.processed_at = func.now()
        event.error = None if event.tenant_id else "unknown_account"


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
