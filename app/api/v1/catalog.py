from uuid import UUID

from fastapi import APIRouter, Request

from app.api.v1.social import BINARY_BODY, Owner
from app.core import catalog
from app.core.errors import InvalidCsv
from app.deps import Authenticated
from app.schemas.sales import ImportResult, ProductIn, ProductOut, QuoteSettings

router = APIRouter(prefix="/catalog")


@router.get("/products")
async def list_products(user: Authenticated) -> list[ProductOut]:
    products = await catalog.list_products(user.identity.tenant_id)
    return [ProductOut.model_validate(product) for product in products]


@router.post("/products")
async def create_product(values: ProductIn, user: Owner) -> ProductOut:
    product = await catalog.create_product(user.identity.tenant_id, values)
    return ProductOut.model_validate(product)


@router.put("/products/{product_id}")
async def update_product(product_id: UUID, values: ProductIn, user: Owner) -> ProductOut:
    product = await catalog.update_product(user.identity.tenant_id, product_id, values)
    return ProductOut.model_validate(product)


@router.post("/import", openapi_extra=BINARY_BODY)
async def import_products(request: Request, user: Owner) -> ImportResult:
    """The CSV file is the body of the request."""
    content = bytearray()
    async for chunk in request.stream():
        content += chunk
        if len(content) > catalog.MAX_CSV_BYTES:
            raise InvalidCsv("Fichier trop lourd.")
    count = await catalog.import_products(user.identity.tenant_id, bytes(content))
    return ImportResult(imported=count)


@router.get("/quote-settings")
async def read_quote_settings(user: Authenticated) -> QuoteSettings:
    return await catalog.get_quote_settings(user.identity.tenant_id)


@router.put("/quote-settings")
async def update_quote_settings(settings: QuoteSettings, user: Owner) -> QuoteSettings:
    await catalog.save_quote_settings(user.identity.tenant_id, settings)
    return settings
