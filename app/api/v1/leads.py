from fastapi import APIRouter

from app.core import leads
from app.deps import Authenticated
from app.schemas.leads import LeadOut

router = APIRouter(prefix="/leads")


@router.get("")
async def list_leads(user: Authenticated) -> list[LeadOut]:
    rows = await leads.list_leads(user.identity.tenant_id)
    return [LeadOut.from_model(lead, contact, message) for lead, contact, message in rows]
