"""Sending of a validated quote, in the private conversation of the prospect.

Only within 24 h of their last private message: there is no approved template for a document.
"""

from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.connectors.whatsapp import get_whatsapp
from app.core import approvals, crypto, events, followups, replies, storage
from app.core.quotes import SEND_QUOTE, private_channel
from app.core.social import get_page_responder
from app.db import tenant_session
from app.models import Contact, Lead, Quote, SocialAccount, SocialInteraction

# Stages that a sent quote moves forward; later ones are kept.
EARLIER_STAGES = ("new", "contacted", "qualified")


async def _send(tenant_id: UUID, quote_id: UUID, text: str) -> SocialInteraction:
    async with tenant_session(tenant_id) as db:
        query = (
            select(Quote, Contact.external_id)
            .join(Lead, Lead.id == Quote.lead_id)
            .join(Contact, Contact.id == Lead.contact_id)
            .where(Quote.id == quote_id, Quote.status == "pending_approval")
        )
        found = (await db.execute(query)).one_or_none()
        if found is None:
            raise replies.ReplyNotAllowed
        quote, author_id = found
        item = await private_channel(db, author_id)
        if item is None or await replies.has_opted_out(db, item.author_external_id):
            raise replies.ReplyNotAllowed
        page = await db.get(SocialAccount, item.account_id) if item.account_id else None
    if replies.window_end(item.received_at) <= datetime.now(UTC):
        raise replies.ReplyNotAllowed
    name, content = f"{quote.number}.pdf", storage.read(quote.pdf_path)
    if item.kind == "whatsapp":
        await get_whatsapp().send_document(item.author_external_id, name, content, text)
    elif page is not None:
        token = crypto.decrypt(page.access_token_enc)
        responder = get_page_responder()
        await responder.send_message(page.external_id, token, item.author_external_id, text)
        await responder.send_file(
            page.external_id, token, item.author_external_id, name, content, "application/pdf"
        )
    else:
        raise replies.ReplyNotAllowed
    return item


async def _finish(db: AsyncSession, quote_id: UUID, status: str) -> Quote | None:
    quote: Quote | None = await db.scalar(
        update(Quote)
        .where(Quote.id == quote_id, Quote.status == "pending_approval")
        .values(status=status)
        .returning(Quote)
    )
    if quote is not None:
        events.record(db, quote.tenant_id, f"quote.{status}", "quote", quote_id)
    return quote


@approvals.register(SEND_QUOTE)
async def _execute(tenant_id: UUID, params: dict[str, Any], text: str) -> None:
    quote_id = UUID(params["quote_id"])
    item = None
    try:
        item = await _send(tenant_id, quote_id, text)
    finally:
        async with tenant_session(tenant_id) as db:
            quote = await _finish(db, quote_id, "sent" if item else "failed")
            if item and quote and quote.lead_id:
                lead = await db.get_one(Lead, quote.lead_id)
                if lead.stage in EARLIER_STAGES:
                    lead.stage = "quote_sent"
                await followups.plan(db, item)


@approvals.register_closer(SEND_QUOTE)
async def _close(db: AsyncSession, params: dict[str, Any], status: str) -> None:
    """A refused or expired quote is dropped; its number is not reused."""
    # Demo data created before the catalog holds a request without any quote.
    if "quote_id" in params:
        await _finish(db, UUID(params["quote_id"]), "cancelled")
