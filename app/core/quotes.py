"""Quotes made from the catalog. Creating one only asks for the validation of its sending."""

import asyncio
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID, uuid4

from sqlalchemy import Integer, cast, func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import approvals, catalog, events, leads, quote_pdf, replies, storage
from app.core.errors import ProductNotFound, ProspectNotFound, QuoteNotFound
from app.core.queue import enqueue
from app.db import tenant_session
from app.models import Contact, Lead, Product, Quote, QuoteLine, SocialInteraction
from app.schemas.sales import QuoteItem

SEND_QUOTE = "send_quote"
PRIVATE_KINDS = ("message", "whatsapp")


async def private_channel(db: AsyncSession, author_id: str) -> SocialInteraction | None:
    """The last private message of the prospect: where their quote can be sent."""
    query = (
        select(SocialInteraction)
        .where(
            SocialInteraction.author_external_id.in_(await leads.identities(db, author_id)),
            SocialInteraction.kind.in_(PRIVATE_KINDS),
        )
        .order_by(SocialInteraction.received_at.desc())
        .limit(1)
    )
    found: SocialInteraction | None = await db.scalar(query)
    return found


async def _next_number(db: AsyncSession, tenant_id: UUID, year: int) -> str:
    """One quote at a time per tenant, so that two never get the same number."""
    await db.execute(
        text("SELECT pg_advisory_xact_lock(hashtext(:key))"), {"key": f"quote:{tenant_id}"}
    )
    prefix = f"D-{year}-"
    sequence = cast(func.split_part(Quote.number, "-", 3), Integer)
    query = select(func.max(sequence)).where(Quote.number.startswith(prefix))
    return f"{prefix}{(await db.scalar(query) or 0) + 1:04d}"


async def _lines(db: AsyncSession, tenant_id: UUID, items: list[QuoteItem]) -> list[QuoteLine]:
    wanted = [item.product_id for item in items]
    query = select(Product).where(Product.id.in_(wanted), Product.active)
    products = {product.id: product for product in await db.scalars(query)}
    lines = []
    for position, item in enumerate(items):
        product = products.get(item.product_id)
        if product is None:
            raise ProductNotFound
        lines.append(
            QuoteLine(
                tenant_id=tenant_id,
                position=position,
                label=product.name,
                unit=product.unit,
                quantity=item.quantity,
                unit_price_gnf=product.unit_price_gnf,
                line_total_gnf=product.unit_price_gnf * item.quantity,
                price_is_minimum=product.price_is_minimum,
            )
        )
    return lines


def _cover_message(quote: Quote) -> str:
    message = (
        f"Bonjour, voici notre devis {quote.number} d'un montant total de "
        f"{quote_pdf.format_gnf(quote.total_gnf)}, valable jusqu'au "
        f"{quote_pdf.format_date(quote.valid_until)}."
    )
    if quote.deposit_gnf:
        message += f" Acompte à la commande : {quote_pdf.format_gnf(quote.deposit_gnf)}."
    return f"{message} Nous restons à votre disposition."


async def _request_sending(db: AsyncSession, quote: Quote, author_id: str) -> UUID:
    item = await private_channel(db, author_id)
    now, expires_at = datetime.now(UTC), None
    if item is not None and replies.window_end(item.received_at) > now:
        expires_at = min(replies.window_end(item.received_at), now + timedelta(hours=24))
    return await approvals.add_request(
        db,
        quote.tenant_id,
        agent="sales",
        action_type=SEND_QUOTE,
        # No name here: this label is copied into notifications.
        target_label=f"Devis {quote.number}",
        draft=_cover_message(quote),
        params={"quote_id": str(quote.id)},
        expires_at=expires_at,
    )


async def create(tenant_id: UUID, lead_id: UUID, items: list[QuoteItem]) -> Quote:
    settings = await catalog.get_quote_settings(tenant_id)
    today = datetime.now(UTC).date()
    query = select(Contact).join(Lead, Lead.contact_id == Contact.id).where(Lead.id == lead_id)
    async with tenant_session(tenant_id) as db:
        contact = await db.scalar(query)
        if contact is None:
            raise ProspectNotFound
        lines = await _lines(db, tenant_id, items)
        total = sum(line.line_total_gnf for line in lines)
        quote = Quote(
            id=uuid4(),
            tenant_id=tenant_id,
            lead_id=lead_id,
            number=await _next_number(db, tenant_id, today.year),
            customer_name=contact.name or contact.external_id,
            total_gnf=total,
            deposit_gnf=total * settings.deposit_percent // 100,
            valid_until=today + timedelta(days=settings.validity_days),
        )
        html = quote_pdf.build_html(settings, quote, lines, today)
        content = await asyncio.to_thread(quote_pdf.render, html)
        quote.pdf_path = storage.save(tenant_id, content)
        db.add(quote)
        await db.flush()
        for line in lines:
            line.quote_id = quote.id
        db.add_all(lines)
        events.record(db, tenant_id, "quote.created", "quote", quote.id)
        approval_id = await _request_sending(db, quote, contact.external_id)
    await enqueue("notify_approval_task", tenant_id, approval_id)
    return quote


async def has_pending(tenant_id: UUID, lead_id: UUID) -> bool:
    query = select(Quote.id).where(Quote.lead_id == lead_id, Quote.status == "pending_approval")
    async with tenant_session(tenant_id) as db:
        return await db.scalar(query.limit(1)) is not None


async def list_quotes(tenant_id: UUID) -> Sequence[Quote]:
    async with tenant_session(tenant_id) as db:
        return (await db.scalars(select(Quote).order_by(Quote.number.desc()))).all()


async def pdf_file(tenant_id: UUID, quote_id: UUID) -> tuple[Path, str]:
    async with tenant_session(tenant_id) as db:
        quote = await db.get(Quote, quote_id)
    if quote is None:
        raise QuoteNotFound
    return storage.path(quote.pdf_path), f"{quote.number}.pdf"
