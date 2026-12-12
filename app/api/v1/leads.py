from uuid import UUID

from fastapi import APIRouter

from app.api.v1.social import Owner
from app.core import followups, leads, pipeline
from app.deps import Authenticated
from app.schemas.dashboard import LeadMove
from app.schemas.leads import LeadOut

router = APIRouter(prefix="/leads")


@router.get("")
async def list_leads(user: Authenticated) -> list[LeadOut]:
    rows = await leads.list_leads(user.identity.tenant_id)
    sequences = await followups.latest(user.identity.tenant_id)
    return [LeadOut.from_model(*row, sequences.get(row[0].id, [])) for row in rows]


@router.post("/{lead_id}/move", status_code=204)
async def move_lead(lead_id: UUID, move: LeadMove, user: Owner) -> None:
    await pipeline.move(user.identity.tenant_id, lead_id, move.action)
