from uuid import UUID

from fastapi import APIRouter
from fastapi.responses import FileResponse

from app.core import quotes
from app.deps import Authenticated
from app.schemas.sales import QuoteOut, QuoteRequest

router = APIRouter(prefix="/quotes")


@router.get("")
async def list_quotes(user: Authenticated) -> list[QuoteOut]:
    found = await quotes.list_quotes(user.identity.tenant_id)
    return [QuoteOut.from_model(quote) for quote in found]


@router.post("")
async def create_quote(body: QuoteRequest, user: Authenticated) -> QuoteOut:
    """Make the PDF and ask for its validation; nothing is sent here."""
    quote = await quotes.create(user.identity.tenant_id, body.lead_id, body.lines)
    return QuoteOut.from_model(quote)


@router.get("/{quote_id}/pdf", response_class=FileResponse)
async def read_quote_pdf(quote_id: UUID, user: Authenticated) -> FileResponse:
    file, name = await quotes.pdf_file(user.identity.tenant_id, quote_id)
    return FileResponse(
        file,
        media_type="application/pdf",
        filename=name,
        content_disposition_type="inline",
        headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "private, no-store"},
    )
