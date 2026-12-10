"""Prospects: people who showed interest, qualified by the sales agent."""

from uuid import UUID

from sqlalchemy import func, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.core import events
from app.core.scoring import Score, score_lead
from app.db import tenant_session
from app.models import Contact, FollowUp, Lead, Quote, SocialInteraction
from app.schemas.leads import Qualification

LIST_LIMIT = 100
HISTORY_LIMIT = 10
SOURCES = {"comment": "facebook", "message": "messenger", "whatsapp": "whatsapp"}
# Stages in which the sales agent still gathers the qualification.
QUALIFYING_STAGES = ("new", "contacted")


async def _contact(db: AsyncSession, author_id: str) -> Contact | None:
    """A person is known by the identifier of their comments or of their private messages."""
    query = select(Contact).where(
        or_(Contact.external_id == author_id, Contact.messenger_id == author_id)
    )
    found: Contact | None = await db.scalar(query)
    return found


async def find_lead(db: AsyncSession, author_id: str) -> Lead | None:
    contact = await _contact(db, author_id)
    if contact is None:
        return None
    found: Lead | None = await db.scalar(select(Lead).where(Lead.contact_id == contact.id))
    return found


async def identities(db: AsyncSession, author_id: str) -> list[str]:
    contact = await _contact(db, author_id)
    if contact is None:
        return [author_id]
    return [one for one in (contact.external_id, contact.messenger_id) if one]


async def create_lead(db: AsyncSession, item: SocialInteraction) -> bool:
    """One prospect per person; return whether this interaction created it."""
    if await _contact(db, item.author_external_id):
        return False
    contact_id = await db.scalar(
        insert(Contact)
        .values(
            tenant_id=item.tenant_id,
            name=item.author_name,
            source=SOURCES[item.kind],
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
    lead = await find_lead(db, author_id)
    if lead is not None:
        await db.execute(update(Lead).where(Lead.id == lead.id).values(last_activity_at=func.now()))


async def mark_contacted(db: AsyncSession, author_id: str) -> None:
    lead = await find_lead(db, author_id)
    if lead is not None and lead.stage == "new":
        lead.stage = "contacted"
        lead.last_activity_at = func.now()


async def link_messenger(db: AsyncSession, author_id: str, messenger_id: str) -> None:
    """Attach the private identifier of a commenter, so that they stay a single prospect.

    If they had already written in private, that second record is merged and removed.
    """
    contact = await _contact(db, author_id)
    if contact is None or messenger_id in (contact.external_id, contact.messenger_id):
        return
    duplicate = await _contact(db, messenger_id)
    if duplicate is not None:
        kept = await find_lead(db, author_id)
        merged = await find_lead(db, messenger_id)
        if kept is not None and merged is not None:
            for name in Qualification.model_fields:
                if getattr(kept, name) is None:
                    setattr(kept, name, getattr(merged, name))
            await db.execute(
                update(FollowUp).where(FollowUp.lead_id == merged.id).values(lead_id=kept.id)
            )
            await db.execute(
                update(Quote).where(Quote.lead_id == merged.id).values(lead_id=kept.id)
            )
            events.record(db, kept.tenant_id, "lead.merged", "lead", kept.id)
        await db.delete(duplicate)
        await db.flush()
    contact.messenger_id = messenger_id


async def is_qualifying(db: AsyncSession, author_id: str) -> bool:
    lead = await find_lead(db, author_id)
    return lead is not None and lead.stage in QUALIFYING_STAGES


async def apply_qualification(db: AsyncSession, author_id: str, found: Qualification) -> None:
    """Unknown values never erase known ones; a complete sheet makes the prospect qualified."""
    lead = await find_lead(db, author_id)
    if lead is None:
        return
    for name in Qualification.model_fields:
        value = getattr(found, name)
        if value is not None:
            setattr(lead, name, value)
    complete = all(getattr(lead, name) is not None for name in Qualification.model_fields)
    if complete and lead.stage in QUALIFYING_STAGES:
        lead.stage = "qualified"
        events.record(db, lead.tenant_id, "lead.qualified", "lead", lead.id)


async def qualification_context(
    item: SocialInteraction,
) -> tuple[Qualification, list[dict[str, str]]]:
    """The sheet as it is and the last exchanges with the person, oldest first."""
    async with tenant_session(item.tenant_id) as db:
        lead = await find_lead(db, item.author_external_id)
        authors = await identities(db, item.author_external_id)
        query = (
            select(SocialInteraction)
            .where(
                SocialInteraction.author_external_id.in_(authors),
                SocialInteraction.received_at <= item.received_at,
            )
            .order_by(SocialInteraction.received_at.desc())
            .limit(HISTORY_LIMIT)
        )
        exchanges = (await db.scalars(query)).all()
    sheet = Qualification.model_validate(
        {name: getattr(lead, name, None) for name in Qualification.model_fields}
    )
    history = []
    for exchange in reversed(exchanges):
        history.append({"from": "prospect", "text": exchange.text})
        if exchange.status == "replied" and exchange.reply_draft:
            history.append({"from": "company", "text": exchange.reply_draft})
    return sheet, history


async def list_leads(tenant_id: UUID) -> list[tuple[Lead, Contact, str | None, Score]]:
    """The most recently active prospects, best score first."""
    exchange = aliased(SocialInteraction)
    interactions = (
        select(func.count())
        .where(
            or_(
                exchange.author_external_id == Contact.external_id,
                exchange.author_external_id == Contact.messenger_id,
            )
        )
        .scalar_subquery()
    )
    query = (
        select(Lead, Contact, SocialInteraction.text, interactions)
        .join(Contact, Contact.id == Lead.contact_id)
        .outerjoin(SocialInteraction, SocialInteraction.id == Lead.source_interaction_id)
        .order_by(Lead.last_activity_at.desc())
        .limit(LIST_LIMIT)
    )
    async with tenant_session(tenant_id) as db:
        rows = (await db.execute(query)).all()
    scored = [
        (lead, contact, text, score_lead(contact.source, count, lead.budget_gnf, lead.timeline))
        for lead, contact, text, count in rows
    ]
    return sorted(scored, key=lambda row: row[3].value, reverse=True)
