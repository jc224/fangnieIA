"""Tools of the sales agent. None of them sends anything: a quote waits for its validation."""

from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.agents.base import Tool, ToolRejected
from app.agents.tools.inbound_tools import check_reply
from app.core import catalog, leads, quotes
from app.core.errors import AppError
from app.db import tenant_session
from app.schemas.leads import Qualification
from app.schemas.sales import QuoteItem
from app.schemas.social import BusinessProfile


class QualificationUpdate(Qualification):
    reply: str = Field(min_length=1, max_length=1000)


def maj_qualification(profile: BusinessProfile, saved: list[QualificationUpdate]) -> Tool:
    async def run(update: QualificationUpdate) -> dict[str, Any]:
        check_reply(profile, update.reply)
        saved.append(update)
        return {"saved": 1}

    return Tool(
        name="maj_qualification",
        description=(
            "Enregistre ce que le prospect a dit de son projet et la réponse proposée, "
            "qui sera validée par un humain."
        ),
        args=QualificationUpdate,
        risk="write",
        run=run,
    )


class ProductSearch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: str = Field(max_length=200)


class PriceLookup(BaseModel):
    model_config = ConfigDict(extra="forbid")

    product_id: UUID


class QuoteDraft(BaseModel):
    model_config = ConfigDict(extra="forbid")

    lines: list[QuoteItem] = Field(min_length=1, max_length=20)


def chercher_produit(tenant_id: UUID) -> Tool:
    async def run(search: ProductSearch) -> dict[str, Any]:
        found = await catalog.search(tenant_id, search.query)
        return {
            "products": [
                {
                    "product_id": str(one.id),
                    "name": one.name,
                    "unit": one.unit,
                    "description": one.description,
                }
                for one in found
            ]
        }

    return Tool(
        name="chercher_produit",
        description="Cherche des produits ou services du catalogue, sans leurs prix.",
        args=ProductSearch,
        risk="read",
        run=run,
    )


def obtenir_prix(tenant_id: UUID) -> Tool:
    async def run(lookup: PriceLookup) -> dict[str, Any]:
        try:
            product = await catalog.get_active_product(tenant_id, lookup.product_id)
        except AppError as failure:
            raise ToolRejected(failure.detail) from failure
        return {
            "name": product.name,
            "unit": product.unit,
            "unit_price_gnf": product.unit_price_gnf,
            "price_is_minimum": product.price_is_minimum,
        }

    return Tool(
        name="obtenir_prix",
        description="Donne le prix du catalogue d'un produit, le seul qui puisse être annoncé.",
        args=PriceLookup,
        risk="read",
        run=run,
    )


def generer_devis(tenant_id: UUID, author_id: str) -> Tool:
    async def run(draft: QuoteDraft) -> dict[str, Any]:
        async with tenant_session(tenant_id) as db:
            lead = await leads.find_lead(db, author_id)
        if lead is None:
            raise ToolRejected("Pas encore de fiche prospect : réponds sans préparer de devis.")
        if await quotes.has_pending(tenant_id, lead.id):
            raise ToolRejected("Un devis attend déjà d'être validé pour ce prospect.")
        try:
            quote = await quotes.create(tenant_id, lead.id, draft.lines)
        except AppError as failure:
            raise ToolRejected(failure.detail) from failure
        return {
            "number": quote.number,
            "total_gnf": quote.total_gnf,
            "deposit_gnf": quote.deposit_gnf,
            "valid_until": quote.valid_until.isoformat(),
            "status": "en attente de validation par l'équipe",
        }

    return Tool(
        name="generer_devis",
        description=(
            "Prépare le devis PDF du prospect aux prix du catalogue. Il n'est envoyé "
            "qu'après validation par un humain."
        ),
        args=QuoteDraft,
        risk="write",
        run=run,
    )
