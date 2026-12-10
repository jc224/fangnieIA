"""Prospects: people who showed interest on a page, handed over to the sales agent."""

from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import Row, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import events
from app.db import tenant_session
from app.models import Contact, Lead, SocialInteraction

LIST_LIMIT = 100


async def create_lead(db: AsyncSession, item: SocialInteraction) -> bool:
    """One prospect per person; return whether this interaction created it."""
    contact_id = await db.scalar(
        insert(Contact)
        .values(
            tenant_id=item.tenant_id,
            name=item.author_name,
            source="facebook" if item.kind == "comment" else "messenger",
            external_id=item.author_external_id,
        )
        .on_conflict_do_nothing(index_elements=["tenant_id", "external_id"])
        .returning(Contact.id)
    )
    if contact_id is None:
        return False
    lead = Lead(tenant_id=item.tenant_id, contact_id=contact_id, source_interaction_id=item.id)
    db.add(lead)
    await db.flush()
    events.record(db, item.tenant_id, "lead.created", "lead", lead.id)
    return True


async def record_activity(db: AsyncSession, author_id: str) -> None:
    """A prospect who writes again is kept: the retention starts over."""
    contact = select(Contact.id).where(Contact.external_id == author_id)
    await db.execute(
        update(Lead).where(Lead.contact_id.in_(contact)).values(last_activity_at=func.now())
    )


async def mark_contacted(db: AsyncSession, interaction_id: UUID) -> None:
    await db.execute(
        update(Lead)
        .where(Lead.source_interaction_id == interaction_id, Lead.stage == "new")
        .values(stage="contacted", last_activity_at=func.now())
    )


async def list_leads(tenant_id: UUID) -> Sequence[Row[Lead, Contact, str]]:
    """Latest activity first, with the message that showed the interest while it is kept."""
    query = (
        select(Lead, Contact, SocialInteraction.text)
        .join(Contact, Contact.id == Lead.contact_id)
        .outerjoin(SocialInteraction, SocialInteraction.id == Lead.source_interaction_id)
        .order_by(Lead.last_activity_at.desc())
        .limit(LIST_LIMIT)
    )
    async with tenant_session(tenant_id) as db:
        return (await db.execute(query)).all()
