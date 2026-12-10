from datetime import date
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.models import Quote

MAX_PRICE_GNF = 10**12
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
Unit = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]


class ProductIn(BaseModel):
    name: Name
    description: str = Field("", max_length=500)
    unit: Unit = "forfait"
    unit_price_gnf: int = Field(ge=1, le=MAX_PRICE_GNF)
    price_is_minimum: bool = False
    active: bool = True


class ProductOut(ProductIn):
    model_config = ConfigDict(from_attributes=True)

    id: UUID


class ImportResult(BaseModel):
    imported: int


class QuoteSettings(BaseModel):
    """Header and conditions of the quotes, chosen by the owner."""

    issuer_name: str = Field("", max_length=120)
    issuer_address: str = Field("", max_length=200)
    validity_days: int = Field(15, ge=1, le=365)
    deposit_percent: int = Field(50, ge=0, le=100)
    color: str = Field("#f2b705", pattern=r"^#[0-9a-fA-F]{6}$")


class QuoteItem(BaseModel):
    """No price here: it always comes from the catalog."""

    model_config = ConfigDict(extra="forbid")

    product_id: UUID
    quantity: int = Field(ge=1, le=1000)


class QuoteRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    lead_id: UUID
    lines: list[QuoteItem] = Field(min_length=1, max_length=20)


def quote_url(quote_id: UUID | str | None) -> str | None:
    return f"/api/v1/quotes/{quote_id}/pdf" if quote_id else None


class QuoteOut(BaseModel):
    id: UUID
    lead_id: UUID | None
    number: str
    status: Literal["pending_approval", "sent", "cancelled", "failed", "accepted", "paid"]
    total_gnf: int
    deposit_gnf: int
    valid_until: date
    pdf_url: str

    @classmethod
    def from_model(cls, quote: Quote) -> "QuoteOut":
        stored = set(cls.model_fields) - {"pdf_url"}
        values = {name: getattr(quote, name) for name in stored}
        return cls.model_validate(values | {"pdf_url": quote_url(quote.id)})
