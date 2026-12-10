from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, Depends

from app.core import billing, payments
from app.deps import Authenticated, require_owner
from app.models import Invoice, Payment
from app.schemas.payments import (
    InvoiceOut,
    InvoicePayment,
    PaymentLinkRequest,
    PaymentOut,
    PaymentRequested,
    SubscriptionOut,
)

router = APIRouter()
subscription = APIRouter(prefix="/subscription", dependencies=[Depends(require_owner)])


@router.get("/payments")
async def list_payments(user: Authenticated) -> list[PaymentOut]:
    found = await payments.list_quote_payments(user.identity.tenant_id)
    return [PaymentOut.model_validate(payment) for payment in found]


@router.post("/quotes/{quote_id}/payment-link")
async def request_payment_link(
    quote_id: UUID, body: PaymentLinkRequest, user: Authenticated
) -> PaymentRequested:
    """Ask for the validation of a link; nothing is created or sent here."""
    tenant_id = user.identity.tenant_id
    approval_id = await payments.request_quote_link(tenant_id, quote_id, body.part)
    return PaymentRequested(approval_id=approval_id)


def _invoice(invoice: Invoice, payment: Payment | None, creating: bool) -> InvoiceOut:
    paid_by, link = None, None
    if payment is not None and payment.status == "paid":
        paid_by = payment.method
    elif payment is not None and payment.status == "pending":
        link = payment.payment_url if payment.expires_at > datetime.now(UTC) else None
    values = {
        "id": invoice.id,
        "number": invoice.number,
        "period_start": invoice.period_start,
        "amount_gnf": invoice.amount_gnf,
        "status": invoice.status,
        "method": paid_by,
        "payment_url": link,
        "creating_link": creating,
    }
    return InvoiceOut.model_validate(values)


async def _overview(tenant_id: UUID) -> SubscriptionOut:
    await billing.ensure_invoice(tenant_id)
    plan = await billing.get_plan(tenant_id)
    found = await billing.list_invoices(tenant_id)
    values = {
        "plan": plan,
        "price_gnf": billing.PLAN_PRICES_GNF.get(plan),
        "next_invoice_on": billing.next_period(datetime.now(UTC).date()),
        "invoices": [_invoice(*one) for one in found],
    }
    return SubscriptionOut.model_validate(values)


@subscription.get("")
async def read_subscription(user: Authenticated) -> SubscriptionOut:
    return await _overview(user.identity.tenant_id)


@subscription.post("/invoices/{invoice_id}/pay")
async def pay_invoice(
    invoice_id: UUID, body: InvoicePayment, user: Authenticated
) -> SubscriptionOut:
    identity = user.identity
    await billing.pay(identity.tenant_id, identity.user_id, invoice_id, body.method)
    return await _overview(identity.tenant_id)


router.include_router(subscription)
