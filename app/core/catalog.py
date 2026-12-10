"""Catalog of a tenant and settings of its quotes."""

import csv
import io
from collections.abc import Sequence
from uuid import UUID

from pydantic import ValidationError
from sqlalchemy import or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError

from app.core import events, leads
from app.core.claims import prices
from app.core.errors import DuplicateProduct, InvalidCsv, ProductNotFound
from app.db import global_session, tenant_session
from app.models import Product, Quote, QuoteLine, Tenant
from app.schemas.sales import ProductIn, QuoteSettings
from app.schemas.social import BusinessProfile

MAX_CSV_BYTES = 200 * 1024
MAX_CSV_ROWS = 500
SEARCH_LIMIT = 20
CSV_COLUMNS = {
    "nom": "name",
    "description": "description",
    "unite": "unit",
    "prix": "unit_price_gnf",
    "a_partir_de": "price_is_minimum",
}


async def list_products(tenant_id: UUID) -> Sequence[Product]:
    async with tenant_session(tenant_id) as db:
        return (await db.scalars(select(Product).order_by(Product.name))).all()


async def search(tenant_id: UUID, words: str) -> Sequence[Product]:
    """Active products matching one of the words; the whole catalog if none does."""
    matches = [
        column.icontains(word, autoescape=True)
        for word in words.split()
        if len(word) > 2
        for column in (Product.name, Product.description)
    ]
    query = select(Product).where(Product.active).order_by(Product.name).limit(SEARCH_LIMIT)
    async with tenant_session(tenant_id) as db:
        found = (await db.scalars(query.where(or_(*matches)))).all() if matches else []
        return found or (await db.scalars(query)).all()


async def get_active_product(tenant_id: UUID, product_id: UUID) -> Product:
    async with tenant_session(tenant_id) as db:
        product = await db.get(Product, product_id)
    if product is None or not product.active:
        raise ProductNotFound
    return product


async def create_product(tenant_id: UUID, values: ProductIn) -> Product:
    product = Product(tenant_id=tenant_id, **values.model_dump())
    try:
        async with tenant_session(tenant_id) as db:
            db.add(product)
            await db.flush()
            events.record(db, tenant_id, "product.created", "product", product.id)
    except IntegrityError as failure:
        raise DuplicateProduct from failure
    return product


async def update_product(tenant_id: UUID, product_id: UUID, values: ProductIn) -> Product:
    try:
        async with tenant_session(tenant_id) as db:
            product: Product | None = await db.scalar(
                update(Product)
                .where(Product.id == product_id)
                .values(**values.model_dump())
                .returning(Product)
            )
            if product is None:
                raise ProductNotFound
            events.record(db, tenant_id, "product.updated", "product", product_id)
    except IntegrityError as failure:
        raise DuplicateProduct from failure
    return product


def _decode(content: bytes) -> str:
    """Excel in French often saves in the Windows encoding."""
    try:
        return content.decode("utf-8-sig")
    except UnicodeDecodeError:
        return content.decode("cp1252", errors="replace")


def _row(row: dict[str, str]) -> ProductIn:
    values: dict[str, object] = {
        field: row[column].strip()
        for column, field in CSV_COLUMNS.items()
        if (row.get(column) or "").strip()
    }
    # Spaces separate the thousands; anything else is refused rather than guessed.
    values["unit_price_gnf"] = "".join(str(values.get("unit_price_gnf", "")).split())
    if "price_is_minimum" in values:
        values["price_is_minimum"] = str(values["price_is_minimum"]).lower() == "oui"
    return ProductIn.model_validate(values)


def parse_csv(content: bytes) -> list[ProductIn]:
    """All the rows or none: the first refused one is reported with its line number."""
    if len(content) > MAX_CSV_BYTES:
        raise InvalidCsv("Fichier trop lourd.")
    text = _decode(content)
    header = text.split("\n", 1)[0]
    reader = csv.DictReader(io.StringIO(text), delimiter=";" if ";" in header else ",")
    reader.fieldnames = [name.strip().lower() for name in reader.fieldnames or []]
    if not {"nom", "prix"} <= set(reader.fieldnames):
        raise InvalidCsv("Colonnes attendues : nom, prix, unite, description, a_partir_de.")
    found: dict[str, ProductIn] = {}
    for line, row in enumerate(reader, start=2):
        try:
            product = _row(row)
        except ValidationError as failure:
            raise InvalidCsv(f"Ligne {line} : nom ou prix invalide.") from failure
        found[product.name] = product
    if not found or len(found) > MAX_CSV_ROWS:
        raise InvalidCsv(f"Le fichier doit contenir de 1 à {MAX_CSV_ROWS} produits.")
    return list(found.values())


async def import_products(tenant_id: UUID, content: bytes) -> int:
    """A product that already has this name is updated, only in the filled columns."""
    products = parse_csv(content)
    async with tenant_session(tenant_id) as db:
        for product in products:
            statement = insert(Product).values(tenant_id=tenant_id, **product.model_dump())
            await db.execute(
                statement.on_conflict_do_update(
                    index_elements=["tenant_id", "name"],
                    set_=product.model_dump(exclude_unset=True),
                )
            )
        details = {"count": len(products)}
        events.record(db, tenant_id, "catalog.imported", "tenant", tenant_id, details)
    return len(products)


async def get_quote_settings(tenant_id: UUID) -> QuoteSettings:
    # tenant is a global table: always filter on the identifier of the session.
    query = select(Tenant.name, Tenant.quote_settings).where(Tenant.id == tenant_id)
    async with global_session() as db:
        name, stored = (await db.execute(query)).one()
    settings = QuoteSettings.model_validate(stored)
    settings.issuer_name = settings.issuer_name or name
    return settings


async def save_quote_settings(tenant_id: UUID, settings: QuoteSettings) -> None:
    async with tenant_session(tenant_id) as db:
        await db.execute(
            update(Tenant)
            .where(Tenant.id == tenant_id)
            .values(quote_settings=settings.model_dump())
        )
        events.record(db, tenant_id, "quote_settings.updated", "tenant", tenant_id)


async def known_amounts(tenant_id: UUID, profile: BusinessProfile, author_id: str) -> set[int]:
    """What an answer to this person may quote: profile, catalog and their own quotes."""
    allowed = prices(" ".join(profile.model_dump(exclude={"forbidden_topics"}).values()))
    async with tenant_session(tenant_id) as db:
        allowed.update(await db.scalars(select(Product.unit_price_gnf).where(Product.active)))
        lead = await leads.find_lead(db, author_id)
        if lead is not None:
            query = (
                select(
                    Quote.total_gnf,
                    Quote.deposit_gnf,
                    QuoteLine.unit_price_gnf,
                    QuoteLine.line_total_gnf,
                )
                .join(QuoteLine, QuoteLine.quote_id == Quote.id)
                .where(Quote.lead_id == lead.id)
            )
            for row in await db.execute(query):
                allowed.update(row)
    return allowed
