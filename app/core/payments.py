"""Payments by Djomy link: asked, validated, created, then confirmed by Djomy itself.

No link exists before its approval request is approved. The amounts come from the quote
or from the invoice, and nothing is marked paid on the word of a notification.
"""

import logging
from dataclasses import asdict
from datetime import UTC, datetime, time, timedelta
from typing import Any, Literal
from uuid import UUID

from sqlalchemy import and_, func, or_, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.elements import ColumnElement

from app.connectors.djomy import (
    METHOD_CODES,
    LinkRequest,
    PaymentLink,
    ReceivedPayment,
    get_djomy,
)
from app.connectors.whatsapp import get_whatsapp
from app.core import approvals, crypto, events, followups, quote_pdf, replies
from app.core.errors import AppError, PaymentNotAllowed, QuoteNotFound
from app.core.queue import enqueue
from app.core.quotes import private_channel
from app.core.social import get_page_responder
from app.db import global_session, tenant_session
from app.models import (
    ApprovalRequest,
    Contact,
    Invoice,
    Lead,
    Payment,
    Quote,
    SocialAccount,
    SocialInteraction,
    Tenant,
)

CREATE_PAYMENT_LINK = "create_payment_link"
SEND_RECEIPT = "send_receipt"
LINK_LIFETIME = timedelta(days=7)
# Longer than any job: an approved request that started before this has been interrupted.
CREATION_TIMEOUT = timedelta(minutes=15)
# A quote that was sent, whose price the customer may therefore pay.
PAYABLE_STATUSES = ("sent", "accepted")

logger = logging.getLogger(__name__)


def being_created() -> ColumnElement[bool]:
    """Approved requests whose link is still to come."""
    return and_(
        ApprovalRequest.action_type == CREATE_PAYMENT_LINK,
        ApprovalRequest.status == "approved",
        or_(
            ApprovalRequest.executed_at.is_(None),
            ApprovalRequest.executed_at > func.now() - CREATION_TIMEOUT,
        ),
    )


async def check_no_open_payment(
    db: AsyncSession, key: Literal["quote_id", "invoice_id"], value: UUID
) -> None:
    """One link at a time, so that the same amount cannot be paid twice."""
    await db.execute(text("SELECT pg_advisory_xact_lock(hashtext(:key))"), {"key": str(value)})
    requested = select(ApprovalRequest.id).where(
        ApprovalRequest.params[key].astext == str(value),
        or_(
            being_created(),
            and_(
                ApprovalRequest.action_type == CREATE_PAYMENT_LINK,
                ApprovalRequest.status == "pending",
                ApprovalRequest.expires_at > func.now(),
            ),
        ),
    )
    linked = select(Payment.id).where(
        getattr(Payment, key) == value,
        Payment.status == "pending",
        Payment.expires_at > func.now(),
    )
    if await db.scalar(requested.limit(1)) or await db.scalar(linked.limit(1)):
        raise PaymentNotAllowed("Un paiement est déjà en cours pour ce montant.")


async def _paid_total(db: AsyncSession, quote_id: UUID) -> int:
    query = select(func.coalesce(func.sum(Payment.amount_gnf), 0)).where(
        Payment.quote_id == quote_id, Payment.status == "paid"
    )
    return int(await db.scalar(query) or 0)


async def _payable_quote(db: AsyncSession, quote_id: UUID) -> tuple[Quote, str, int]:
    """The quote, the identifier of its prospect and what has already been paid."""
    query = (
        select(Quote, Contact.external_id)
        .outerjoin(Lead, Lead.id == Quote.lead_id)
        .outerjoin(Contact, Contact.id == Lead.contact_id)
        .where(Quote.id == quote_id)
    )
    found = (await db.execute(query)).one_or_none()
    if found is None:
        raise QuoteNotFound
    quote, author_id = found
    if quote.status not in PAYABLE_STATUSES:
        raise PaymentNotAllowed("Seul un devis envoyé et non soldé peut être payé.")
    if quote.status == "sent" and quote.valid_until < datetime.now(UTC).date():
        raise PaymentNotAllowed("Ce devis n'est plus valable.")
    if author_id is None:
        raise PaymentNotAllowed("Le prospect de ce devis a été effacé.")
    return quote, author_id, await _paid_total(db, quote_id)


async def _open_channel(db: AsyncSession, author_id: str) -> SocialInteraction | None:
    """The private conversation, if a message may still leave in it."""
    item = await private_channel(db, author_id)
    if item is None or await replies.has_opted_out(db, item.author_external_id):
        return None
    return item if replies.window_end(item.received_at) > datetime.now(UTC) else None


async def request_quote_link(
    tenant_id: UUID, quote_id: UUID, part: Literal["deposit", "total"]
) -> UUID:
    """Ask for the validation of a link; nothing is created at Djomy here."""
    async with tenant_session(tenant_id) as db:
        await check_no_open_payment(db, "quote_id", quote_id)
        quote, author_id, paid = await _payable_quote(db, quote_id)
        if part == "deposit" and (paid or not quote.deposit_gnf):
            raise PaymentNotAllowed("Aucun acompte n'est dû pour ce devis.")
        amount = quote.deposit_gnf if part == "deposit" else quote.total_gnf - paid
        item = await _open_channel(db, author_id)
        if item is None:
            raise PaymentNotAllowed("Le prospect ne peut plus recevoir de message privé (24 h).")
        label = "l'acompte" if part == "deposit" else "le solde" if paid else "le montant"
        approval_id = await approvals.add_request(
            db,
            tenant_id,
            agent="sales",
            action_type=CREATE_PAYMENT_LINK,
            target_label=f"Devis {quote.number} : {quote_pdf.format_gnf(amount)}",
            draft=(
                f"Voici le lien pour payer {label} du devis {quote.number} : "
                f"{quote_pdf.format_gnf(amount)}, par Orange Money, MTN MoMo ou PayCard."
            ),
            params={"quote_id": str(quote_id), "amount_gnf": amount},
            expires_at=min(
                replies.window_end(item.received_at), datetime.now(UTC) + timedelta(hours=24)
            ),
        )
    await enqueue("notify_approval_task", tenant_id, approval_id)
    return approval_id


async def _send_privately(tenant_id: UUID, author_id: str, message: str) -> None:
    async with tenant_session(tenant_id) as db:
        item = await _open_channel(db, author_id)
        if item is None:
            raise replies.ReplyNotAllowed
        page = await db.get(SocialAccount, item.account_id) if item.account_id else None
    if item.kind == "whatsapp":
        await get_whatsapp().send_message(item.author_external_id, message)
    elif page is not None:
        token = crypto.decrypt(page.access_token_enc)
        await get_page_responder().send_message(
            page.external_id, token, item.author_external_id, message
        )
    else:
        raise replies.ReplyNotAllowed


async def _open_payment(tenant_id: UUID, params: dict[str, Any]) -> tuple[Payment, str | None, str]:
    """Check again what may have changed since the request.

    Return the new payment, whom to send its link to, and the name of the link.
    """
    amount = int(params["amount_gnf"])
    author_id, expires_at = None, datetime.now(UTC) + LINK_LIFETIME
    async with tenant_session(tenant_id) as db:
        if "quote_id" in params:
            quote, author_id, paid = await _payable_quote(db, UUID(params["quote_id"]))
            if amount > quote.total_gnf - paid or await _open_channel(db, author_id) is None:
                raise replies.ReplyNotAllowed
            if quote.status == "sent":
                expires_at = min(expires_at, datetime.combine(quote.valid_until, time.max, UTC))
            name = f"Devis {quote.number}"
            payment = Payment(quote_id=quote.id)
        else:
            invoice = await db.get_one(Invoice, UUID(params["invoice_id"]))
            if invoice.status == "paid":
                raise PaymentNotAllowed("Cette facture est déjà payée.")
            # Short, so that another payment method can be chosen the next day.
            expires_at = datetime.now(UTC) + timedelta(hours=24)
            name = f"Abonnement Fangnie {invoice.number}"
            payment = Payment(invoice_id=invoice.id)
        payment.tenant_id, payment.amount_gnf = tenant_id, amount
        payment.expires_at = expires_at
        db.add(payment)
    return payment, author_id, name


async def _save_link(tenant_id: UUID, payment_id: UUID, link: PaymentLink) -> None:
    async with tenant_session(tenant_id) as db:
        await db.execute(
            update(Payment)
            .where(Payment.id == payment_id)
            .values(provider_ref=link.reference, payment_url=link.url)
        )
        events.record(db, tenant_id, "payment.link_created", "payment", payment_id)


async def _fail(tenant_id: UUID, payment_id: UUID) -> None:
    async with tenant_session(tenant_id) as db:
        failed = await db.scalar(
            update(Payment)
            .where(Payment.id == payment_id, Payment.status == "pending")
            .values(status="failed")
            .returning(Payment.id)
        )
        if failed:
            events.record(db, tenant_id, "payment.failed", "payment", payment_id)


@approvals.register(CREATE_PAYMENT_LINK)
async def _create_link(tenant_id: UUID, params: dict[str, Any], message: str) -> None:
    provider = get_djomy()
    payment, author_id, name = await _open_payment(tenant_id, params)
    methods = [params["method"]] if "method" in params else list(METHOD_CODES)
    try:
        link = await provider.create_link(
            LinkRequest(payment.amount_gnf, name, str(payment.id), payment.expires_at, methods)
        )
        await _save_link(tenant_id, payment.id, link)
        # A subscription link is only shown to the owner who asked for it.
        if author_id:
            await _send_privately(tenant_id, author_id, f"{message}\n\nPayer ici : {link.url}")
    except Exception:
        await _fail(tenant_id, payment.id)
        raise


@approvals.register(SEND_RECEIPT)
async def _send_receipt(tenant_id: UUID, params: dict[str, Any], message: str) -> None:
    query = (
        select(Contact.external_id)
        .join(Lead, Lead.contact_id == Contact.id)
        .join(Quote, Quote.lead_id == Lead.id)
        .where(Quote.id == UUID(params["quote_id"]))
    )
    async with tenant_session(tenant_id) as db:
        author_id = await db.scalar(query)
    if author_id is None:
        raise replies.ReplyNotAllowed
    await _send_privately(tenant_id, author_id, message)


async def _settle_quote(db: AsyncSession, payment: Payment, transaction_id: str) -> UUID | None:
    """Move the quote and its prospect forward; the receipt waits for its validation."""
    quote = await db.get_one(Quote, payment.quote_id)
    remaining = quote.total_gnf - await _paid_total(db, quote.id)
    quote.status = "paid" if remaining <= 0 else "accepted"
    events.record(db, quote.tenant_id, f"quote.{quote.status}", "quote", quote.id)
    lead = await db.get(Lead, quote.lead_id) if quote.lead_id else None
    if lead is None:
        return None
    lead.stage = "won"
    contact = await db.get_one(Contact, lead.contact_id)
    await followups.cancel(db, contact.external_id, "paid")
    item = await _open_channel(db, contact.external_id)
    receipt = (
        f"Nous avons bien reçu votre paiement de {quote_pdf.format_gnf(payment.amount_gnf)} "
        f"pour le devis {quote.number}. "
    )
    if remaining > 0:
        receipt += f"Reste à payer : {quote_pdf.format_gnf(remaining)}. "
    return await approvals.add_request(
        db,
        quote.tenant_id,
        agent="sales",
        action_type=SEND_RECEIPT,
        target_label=f"Devis {quote.number} : paiement reçu",
        draft=f"{receipt}Référence : {transaction_id}. Merci.",
        params={"quote_id": str(quote.id)},
        expires_at=replies.window_end(item.received_at) if item else None,
    )


async def _mark_paid(tenant_id: UUID, payment_id: UUID, received: ReceivedPayment) -> None:
    proof = asdict(received) | {"amount": str(received.amount)}
    approval_id = None
    async with tenant_session(tenant_id) as db:
        # Atomic: a notification received twice changes nothing the second time.
        payment = await db.scalar(
            update(Payment)
            .where(Payment.id == payment_id, Payment.status != "paid")
            .values(status="paid", paid_at=func.now(), method=received.method, raw=proof)
            .returning(Payment)
        )
        if payment is None:
            return
        details = {"amount_gnf": payment.amount_gnf}
        events.record(db, tenant_id, "payment.paid", "payment", payment_id, details)
        if payment.quote_id:
            approval_id = await _settle_quote(db, payment, received.transaction_id)
        else:
            invoice = await db.get_one(Invoice, payment.invoice_id)
            invoice.status = "paid"
    if approval_id:
        await enqueue("notify_approval_task", tenant_id, approval_id)


async def confirm(tenant_id: UUID, payment_id: UUID) -> None:
    """Ask Djomy what was received on the link; only its answer marks the payment paid."""
    async with tenant_session(tenant_id) as db:
        payment = await db.get(Payment, payment_id)
    if payment is None or payment.status == "paid" or payment.provider_ref is None:
        return
    for received in await get_djomy().link_payments(payment.provider_ref):
        if (
            received.status == "SUCCESS"
            and received.currency == payment.currency
            and received.amount >= payment.amount_gnf
        ):
            await _mark_paid(tenant_id, payment_id, received)
            return


async def _reconcile_tenant(tenant_id: UUID) -> None:
    query = select(Payment.id, Payment.expires_at).where(Payment.status == "pending")
    async with tenant_session(tenant_id) as db:
        pending = (await db.execute(query)).all()
    for payment_id, expires_at in pending:
        try:
            await confirm(tenant_id, payment_id)
        except AppError as failure:
            # Asked again at the next run: an expired link also waits for a real answer.
            logger.warning("payment %s not checked: %s", payment_id, type(failure).__name__)
            continue
        if expires_at <= datetime.now(UTC):
            await _fail(tenant_id, payment_id)


async def reconcile() -> None:
    """Catch the notifications that were lost, and close the links that expired."""
    async with global_session() as db:
        tenant_ids = (await db.scalars(select(Tenant.id))).all()
    for tenant_id in tenant_ids:
        await _reconcile_tenant(tenant_id)


async def list_quote_payments(tenant_id: UUID) -> list[Payment]:
    query = select(Payment).where(Payment.quote_id.is_not(None)).order_by(Payment.created_at)
    async with tenant_session(tenant_id) as db:
        return list(await db.scalars(query))
