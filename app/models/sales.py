from datetime import date
from uuid import UUID

from sqlalchemy import BigInteger, CheckConstraint, ForeignKey, UniqueConstraint, text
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
        one_of("status", "pending_approval", "sent", "cancelled", "failed"),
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
