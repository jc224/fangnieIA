from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict

Method = Literal["orange_money", "mtn_momo", "paycard"]


class PaymentLinkRequest(BaseModel):
    """No amount here: it always comes from the quote."""

    model_config = ConfigDict(extra="forbid")

    part: Literal["deposit", "total"]


class PaymentRequested(BaseModel):
    approval_id: UUID


class PaymentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    quote_id: UUID | None
    amount_gnf: int
    status: Literal["pending", "paid", "failed"]
    method: Method | None
    payment_url: str | None
    paid_at: datetime | None


class InvoiceOut(BaseModel):
    id: UUID
    number: str
    period_start: date
    amount_gnf: int
    status: Literal["due", "paid", "overdue"]
    method: Method | None
    # The link to pay, while it is open.
    payment_url: str | None
    creating_link: bool


class SubscriptionOut(BaseModel):
    plan: Literal["discovery", "essential", "pro", "business"]
    price_gnf: int | None
    next_invoice_on: date
    invoices: list[InvoiceOut]


class InvoicePayment(BaseModel):
    model_config = ConfigDict(extra="forbid")

    method: Method
