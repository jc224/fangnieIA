"""Follow-ups of a silent prospect: J+1, J+3 and J+7 after the answer that reached them.

Only planned here; see followup_sending.py for the validation and the sending.
"""

from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import events, leads
from app.db import tenant_session
from app.models import ApprovalRequest, FollowUp, SocialInteraction

OPEN_STATUSES = ("planned", "pending_approval")
DELAYS = {"d1": timedelta(days=1), "d3": timedelta(days=3), "d7": timedelta(days=7)}
# The first one is brought forward, if needed, so that it can be validated within the 24 h
# window; never less than 4 h after the answer.
FIRST_AFTER_MESSAGE = timedelta(hours=20)
FIRST_MINIMUM = timedelta(hours=4)


async def has_written_since(db: AsyncSession, item: SocialInteraction) -> bool:
    authors = await leads.identities(db, item.author_external_id)
    query = select(SocialInteraction.id).where(
        SocialInteraction.author_external_id.in_(authors),
        SocialInteraction.received_at > item.received_at,
    )
    return await db.scalar(query.limit(1)) is not None


async def cancel(db: AsyncSession, author_id: str, reason: str) -> None:
    """Stop what is not sent yet for this person, and withdraw its waiting validation."""
    authors = await leads.identities(db, author_id)
    interactions = select(SocialInteraction.id).where(
        SocialInteraction.author_external_id.in_(authors)
    )
    cancelled = await db.execute(
        update(FollowUp)
        .where(FollowUp.interaction_id.in_(interactions), FollowUp.status.in_(OPEN_STATUSES))
        .values(status="cancelled")
        .returning(FollowUp.id, FollowUp.tenant_id, FollowUp.approval_id)
    )
    for follow_up_id, tenant_id, approval_id in cancelled.all():
        details = {"reason": reason}
        events.record(db, tenant_id, "follow_up.cancelled", "follow_up", follow_up_id, details)
        if approval_id is not None:
            await db.execute(
                update(ApprovalRequest)
                .where(ApprovalRequest.id == approval_id, ApprovalRequest.status == "pending")
                .values(status="expired")
            )


async def plan(db: AsyncSession, item: SocialInteraction) -> None:
    """Called once an answer has reached a prospect in private: the silence starts now."""
    lead = await leads.find_lead(db, item.author_external_id)
    if lead is None or item.escalation_reason or await has_written_since(db, item):
        return
    await cancel(db, item.author_external_id, "replaced")
    now = datetime.now(UTC)
    due = {step: now + delay for step, delay in DELAYS.items()}
    first = min(due["d1"], item.received_at + FIRST_AFTER_MESSAGE)
    due["d1"] = max(now + FIRST_MINIMUM, first)
    # Messenger has no template: nothing can leave after its window.
    steps = ["d1"] if item.kind == "message" else list(DELAYS)
    db.add_all(
        FollowUp(
            tenant_id=item.tenant_id,
            lead_id=lead.id,
            interaction_id=item.id,
            step=step,
            due_at=due[step],
        )
        for step in steps
    )
    events.record(db, item.tenant_id, "follow_up.planned", "lead", lead.id, {"steps": steps})


async def latest(tenant_id: UUID) -> dict[UUID, list[FollowUp]]:
    """The last sequence of each prospect, in the order of its steps."""
    query = select(FollowUp).order_by(FollowUp.created_at.desc(), FollowUp.due_at)
    async with tenant_session(tenant_id) as db:
        found = (await db.scalars(query)).all()
    sequences: dict[UUID, list[FollowUp]] = {}
    for one in found:
        sequence = sequences.setdefault(one.lead_id, [])
        # The steps of a sequence are created in one transaction, hence at the same time.
        if not sequence or sequence[0].created_at == one.created_at:
            sequence.append(one)
    return sequences
