from datetime import date, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import BigInteger, CheckConstraint, ForeignKey, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, IdMixin, TenantMixin, one_of


class Product(IdMixin, TenantMixin, Base):
    """The only source of the prices."""

    __tablename__ = "product"
    __table_args__ = (
        UniqueConstraint("tenant_id", "name"),
        CheckConstraint("unit_price_gnf > 0", name="unit_price_gnf"),
    )

    name: Mapped[str]
    description: Mapped[str] = mapped_column(server_default=text("''"))
    unit: Mapped[str]
    unit_price_gnf: Mapped[int] = mapped_column(BigInteger)
    # "From": the final amount is confirmed after study.
    price_is_minimum: Mapped[bool] = mapped_column(server_default=text("false"))
    active: Mapped[bool] = mapped_column(server_default=text("true"))


class Quote(IdMixin, TenantMixin, Base):
    __tablename__ = "quote"
    __table_args__ = (
        UniqueConstraint("tenant_id", "number"),
        one_of("status", "pending_approval", "sent", "cancelled", "failed", "accepted", "paid"),
    )

    # Kept when the prospect is erased, so that a number is never given twice.
    lead_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("lead.id", ondelete="SET NULL"), index=True
    )
    number: Mapped[str]
    status: Mapped[str] = mapped_column(server_default="pending_approval")
    customer_name: Mapped[str]
    total_gnf: Mapped[int] = mapped_column(BigInteger)
    deposit_gnf: Mapped[int] = mapped_column(BigInteger)
    valid_until: Mapped[date]
    pdf_path: Mapped[str]


class QuoteLine(IdMixin, TenantMixin, Base):
    """Copy of the catalog at the date of the quote: later price changes do not alter it."""

    __tablename__ = "quote_line"

    quote_id: Mapped[UUID] = mapped_column(ForeignKey("quote.id", ondelete="CASCADE"), index=True)
    position: Mapped[int]
    label: Mapped[str]
    unit: Mapped[str]
    quantity: Mapped[int]
    unit_price_gnf: Mapped[int] = mapped_column(BigInteger)
    line_total_gnf: Mapped[int] = mapped_column(BigInteger)
    price_is_minimum: Mapped[bool]


class Invoice(IdMixin, TenantMixin, Base):
    """Subscription of the tenant to Fangnie, one per month."""

    __tablename__ = "invoice"
    __table_args__ = (
        UniqueConstraint("tenant_id", "period_start"),
        one_of("status", "due", "paid", "overdue"),
    )

    number: Mapped[str]
    period_start: Mapped[date]
    amount_gnf: Mapped[int] = mapped_column(BigInteger)
    currency: Mapped[str] = mapped_column(server_default="GNF")
    status: Mapped[str] = mapped_column(server_default="due")


class Payment(IdMixin, TenantMixin, Base):
    """A Djomy link, for a quote or for an invoice; paid only once Djomy confirms it."""

    __tablename__ = "payment"
    __table_args__ = (
        CheckConstraint("amount_gnf > 0", name="amount_gnf"),
        CheckConstraint("(quote_id IS NULL) <> (invoice_id IS NULL)", name="target"),
        one_of("status", "pending", "paid", "failed"),
        one_of("method", "orange_money", "mtn_momo", "paycard"),
    )

    quote_id: Mapped[UUID | None] = mapped_column(ForeignKey("quote.id"), index=True)
    invoice_id: Mapped[UUID | None] = mapped_column(ForeignKey("invoice.id"), index=True)
    amount_gnf: Mapped[int] = mapped_column(BigInteger)
    currency: Mapped[str] = mapped_column(server_default="GNF")
    status: Mapped[str] = mapped_column(server_default="pending")
    # Reference of the link at Djomy.
    provider_ref: Mapped[str | None] = mapped_column(unique=True)
    payment_url: Mapped[str | None]
    method: Mapped[str | None]
    expires_at: Mapped[datetime]
    paid_at: Mapped[datetime | None]
    # What Djomy confirmed, without the account of the payer.
    raw: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
