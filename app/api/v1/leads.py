from fastapi import APIRouter

from app.core import followups, leads
from app.deps import Authenticated
from app.schemas.leads import LeadOut

router = APIRouter(prefix="/leads")


@router.get("")
async def list_leads(user: Authenticated) -> list[LeadOut]:
    rows = await leads.list_leads(user.identity.tenant_id)
    sequences = await followups.latest(user.identity.tenant_id)
    return [LeadOut.from_model(*row, sequences.get(row[0].id, [])) for row in rows]
