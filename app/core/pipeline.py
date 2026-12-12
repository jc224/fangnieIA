"""Manual moves of a prospect in the pipeline. An internal record: nothing is sent."""

from uuid import UUID

from app.core import events, followups
from app.core.errors import ProspectNotFound, StageMoveRefused
from app.db import tenant_session
from app.models import Contact, Lead
from app.schemas.dashboard import MoveAction

NEXT_STAGES = {
    "new": "contacted",
    "contacted": "qualified",
    "qualified": "quote_sent",
    "quote_sent": "negotiation",
    "negotiation": "won",
}
REOPENED_STAGES = {"won": "negotiation", "lost": "contacted"}
CLOSED_STAGES = ("won", "lost")


def _target(stage: str, action: MoveAction) -> str:
    if action == "reopen":
        target = REOPENED_STAGES.get(stage)
    elif action == "lose":
        target = None if stage in CLOSED_STAGES else "lost"
    else:
        target = NEXT_STAGES.get(stage)
    if target is None:
        raise StageMoveRefused
    return target


async def move(tenant_id: UUID, lead_id: UUID, action: MoveAction) -> None:
    async with tenant_session(tenant_id) as db:
        lead = await db.get(Lead, lead_id, with_for_update=True)
        if lead is None:
            raise ProspectNotFound
        lead.stage = _target(lead.stage, action)
        events.record(db, tenant_id, "lead.stage_changed", "lead", lead.id, {"stage": lead.stage})
        # A closed prospect is not reminded any more.
        if lead.stage in CLOSED_STAGES:
            contact = await db.get_one(Contact, lead.contact_id)
            await followups.cancel(db, contact.external_id, "closed")
