"""Incoming platform events: stored once, processed by the worker, then purged."""

import hashlib
import json
from datetime import timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.core import inbound, payments
from app.core.queue import enqueue
from app.db import platform_session
from app.models import Payment, SocialAccount, Tenant, WebhookEvent

PAYLOAD_RETENTION = timedelta(days=7)
WHATSAPP_OBJECT = "whatsapp_business_account"


async def _store(source: str, key: str, payload: dict[str, Any]) -> UUID | None:
    """Return the id to process, or None for a delivery already processed."""
    async with platform_session() as session:
        await session.execute(
            insert(WebhookEvent)
            .values(source=source, idempotency_key=key, payload=payload)
            .on_conflict_do_nothing(index_elements=["idempotency_key"])
        )
        event_id: UUID | None = await session.scalar(
            select(WebhookEvent.id).where(
                WebhookEvent.idempotency_key == key, WebhookEvent.processed_at.is_(None)
            )
        )
    return event_id


async def _receive(source: str, key: str, payload: dict[str, Any]) -> None:
    event_id = await _store(source, f"{source}:{key}", payload)
    # Queued again if a previous delivery was stored but not processed.
    if event_id is not None:
        await enqueue("process_webhook_task", event_id)


async def receive_meta_entries(kind: str, entries: list[Any]) -> None:
    """One row per entry: a single delivery can mix the pages of several tenants."""
    for entry in entries:
        payload = {"object": kind, "entry": entry}
        canonical = json.dumps(payload, sort_keys=True)
        source = "whatsapp" if kind == WHATSAPP_OBJECT else "meta"
        await _receive(source, hashlib.sha256(canonical.encode()).hexdigest(), payload)


async def receive_djomy_event(event_id: str, event: dict[str, Any]) -> None:
    await _receive("djomy", event_id, event)


async def _process_meta(
    session: AsyncSession, event: WebhookEvent, payload: dict[str, Any]
) -> None:
    """Give the event to the tenant owning the page and read what people wrote."""
    entry = payload["entry"]
    page_id = entry.get("id") if isinstance(entry, dict) else None
    event.tenant_id = await session.scalar(
        select(SocialAccount.tenant_id).where(
            SocialAccount.platform == "facebook", SocialAccount.external_id == str(page_id)
        )
    )
    if event.tenant_id:
        # Before marking the event: a failure here leaves it to be processed again.
        await inbound.ingest(event.tenant_id, str(page_id), entry)
    event.error = None if event.tenant_id else "unknown_account"


async def _process_whatsapp(
    session: AsyncSession, event: WebhookEvent, payload: dict[str, Any]
) -> None:
    """Only the configured number is ours; its tenant is the one named in the settings."""
    settings = get_settings()
    entry = payload["entry"]
    if settings.whatsapp_phone_number_id and settings.whatsapp_tenant_slug:
        event.tenant_id = await session.scalar(
            select(Tenant.id).where(Tenant.slug == settings.whatsapp_tenant_slug)
        )
    if event.tenant_id and isinstance(entry, dict):
        await inbound.ingest_whatsapp(event.tenant_id, settings.whatsapp_phone_number_id, entry)
    event.error = None if event.tenant_id else "unknown_account"


async def _process_djomy(
    session: AsyncSession, event: WebhookEvent, payload: dict[str, Any]
) -> None:
    """The notification only says which link to check with Djomy: it proves nothing."""
    reference = str(payload.get("paymentLinkReference"))
    query = select(Payment.tenant_id, Payment.id).where(Payment.provider_ref == reference)
    found = (await session.execute(query)).one_or_none()
    if found is None:
        event.error = "unknown_payment"
        return
    event.tenant_id = found.tenant_id
    if payload.get("eventType") == "payment.success":
        await payments.confirm(found.tenant_id, found.id)


PROCESSORS = {"meta": _process_meta, "whatsapp": _process_whatsapp, "djomy": _process_djomy}


async def process_webhook_event(event_id: UUID) -> None:
    async with platform_session() as session:
        event = await session.scalar(
            select(WebhookEvent)
            .where(WebhookEvent.id == event_id, WebhookEvent.processed_at.is_(None))
            .with_for_update()
        )
        if event is None or event.payload is None:
            return
        process = PROCESSORS[event.source]
        await process(session, event, event.payload)
        event.processed_at = func.now()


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
