"""Monthly subscription of a tenant to Fangnie, paid by Djomy link.

The owner starts each payment: that click approves the request, which creates the link.
An invoice unpaid after 7 days is overdue; the agents then stop only if
SUBSCRIPTION_SUSPENSION is on. Nothing is ever deleted.
"""

from datetime import UTC, date, datetime, timedelta
from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert

from app.core import approvals, events, payments, quote_pdf
from app.core.errors import InvoiceNotFound, PaymentNotAllowed
from app.db import global_session, tenant_session
from app.models import ApprovalRequest, Invoice, Payment, Tenant

# Cahier des charges, section 16. The business offer is billed by hand.
PLAN_PRICES_GNF = {"essential": 150_000, "pro": 350_000}
PAYMENT_GRACE = timedelta(days=7)


async def get_plan(tenant_id: UUID) -> str:
    async with global_session() as db:
        return str(await db.scalar(select(Tenant.plan).where(Tenant.id == tenant_id)))


async def ensure_invoice(tenant_id: UUID) -> None:
    """The invoice of the current month, once, for a paying plan."""
    price = PLAN_PRICES_GNF.get(await get_plan(tenant_id))
    if price is None:
        return
    start = datetime.now(UTC).date().replace(day=1)
    async with tenant_session(tenant_id) as db:
        created = await db.scalar(
            insert(Invoice)
            .values(
                tenant_id=tenant_id,
                number=f"F-{start:%Y-%m}",
                period_start=start,
                amount_gnf=price,
            )
            .on_conflict_do_nothing(index_elements=["tenant_id", "period_start"])
            .returning(Invoice.id)
        )
        if created:
            events.record(db, tenant_id, "invoice.created", "invoice", created)


def next_period(today: date) -> date:
    return (today.replace(day=1) + timedelta(days=32)).replace(day=1)


async def list_invoices(tenant_id: UUID) -> list[tuple[Invoice, Payment | None, bool]]:
    """Each invoice with its latest payment, and whether its link is being created."""
    creating = select(ApprovalRequest.params["invoice_id"].astext).where(payments.being_created())
    linked = select(Payment).where(Payment.invoice_id.is_not(None)).order_by(Payment.created_at)
    async with tenant_session(tenant_id) as db:
        invoices = await db.scalars(select(Invoice).order_by(Invoice.period_start.desc()))
        latest = {payment.invoice_id: payment for payment in await db.scalars(linked)}
        waiting = set(await db.scalars(creating))
        return [(one, latest.get(one.id), str(one.id) in waiting) for one in invoices]


async def pay(tenant_id: UUID, user_id: UUID, invoice_id: UUID, method: str) -> None:
    async with tenant_session(tenant_id) as db:
        invoice = await db.get(Invoice, invoice_id)
        if invoice is None:
            raise InvoiceNotFound
        if invoice.status == "paid":
            raise PaymentNotAllowed("Cette facture est déjà payée.")
        await payments.check_no_open_payment(db, "invoice_id", invoice_id)
        amount = quote_pdf.format_gnf(invoice.amount_gnf)
        approval_id = await approvals.add_request(
            db,
            tenant_id,
            agent="billing",
            action_type=payments.CREATE_PAYMENT_LINK,
            target_label=f"Abonnement {invoice.number} : {amount}",
            draft=f"Lien de paiement de l'abonnement {invoice.number} : {amount}.",
            params={
                "invoice_id": str(invoice_id),
                "amount_gnf": invoice.amount_gnf,
                "method": method,
            },
        )
    await approvals.approve(tenant_id, approval_id, user_id)


async def is_suspended(tenant_id: UUID) -> bool:
    query = select(Invoice.id).where(Invoice.status == "overdue").limit(1)
    async with tenant_session(tenant_id) as db:
        return await db.scalar(query) is not None


async def run_daily() -> None:
    """Issue the invoices of the month and flag the unpaid ones."""
    async with global_session() as db:
        active = select(Tenant.id).where(Tenant.status == "active")
        tenant_ids = (await db.scalars(active)).all()
    for tenant_id in tenant_ids:
        await ensure_invoice(tenant_id)
        async with tenant_session(tenant_id) as db:
            overdue = await db.scalars(
                update(Invoice)
                .where(Invoice.status == "due", Invoice.created_at < func.now() - PAYMENT_GRACE)
                .values(status="overdue")
                .returning(Invoice.id)
            )
            for invoice_id in overdue.all():
                events.record(db, tenant_id, "invoice.overdue", "invoice", invoice_id)
