"""Figures and activity of the tracking screens, computed from the stored data only."""

from datetime import UTC, datetime, timedelta
from typing import get_args
from uuid import UUID

from sqlalchemy import String, cast, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import tenant_session
from app.models import ApprovalRequest, Contact, Event, Lead, Payment, SocialInteraction
from app.schemas.dashboard import ActivityOut, ActivityType, IntentCount, Kpis

ACTIVITY_LIMIT = 30


async def _conversations(db: AsyncSession, since: datetime) -> int:
    """People who wrote; a commenter also known in private is counted once."""
    person = func.coalesce(cast(Contact.id, String), SocialInteraction.author_external_id)
    query = (
        select(func.count(func.distinct(person)))
        .select_from(SocialInteraction)
        .outerjoin(
            Contact,
            or_(
                Contact.external_id == SocialInteraction.author_external_id,
                Contact.messenger_id == SocialInteraction.author_external_id,
            ),
        )
        .where(SocialInteraction.received_at >= since)
    )
    return await db.scalar(query) or 0


async def _revenue(db: AsyncSession, since: datetime) -> int:
    """Confirmed payments of quotes; the subscription to Fangnie is not a sale."""
    query = select(func.coalesce(func.sum(Payment.amount_gnf), 0)).where(
        Payment.status == "paid", Payment.quote_id.is_not(None), Payment.paid_at >= since
    )
    return int(await db.scalar(query) or 0)


async def _intents(db: AsyncSession, since: datetime) -> list[IntentCount]:
    query = (
        select(SocialInteraction.intent, func.count())
        .where(SocialInteraction.received_at >= since, SocialInteraction.intent.is_not(None))
        .group_by(SocialInteraction.intent)
        .order_by(func.count().desc(), SocialInteraction.intent)
    )
    rows = (await db.execute(query)).all()
    total = sum(count for _, count in rows)
    return [
        IntentCount(intent=str(intent), count=count, percent=round(100 * count / total))
        for intent, count in rows
    ]


async def kpis(tenant_id: UUID, days: int) -> Kpis:
    since = datetime.now(UTC) - timedelta(days=days)
    prospects = select(func.count(), func.count().filter(Lead.stage == "won")).where(
        Lead.created_at >= since
    )
    async with tenant_session(tenant_id) as db:
        total, won = (await db.execute(prospects)).one()
        return Kpis(
            conversations=await _conversations(db, since),
            prospects=total,
            # Share of the prospects of the period now won; unknown without any prospect.
            conversion_percent=round(100 * won / total) if total else None,
            revenue_gnf=await _revenue(db, since),
            intents=await _intents(db, since),
        )


async def activity(tenant_id: UUID) -> list[ActivityOut]:
    """The latest entries of the journal that mean something to the team."""
    query = (
        select(Event, ApprovalRequest)
        .outerjoin(ApprovalRequest, ApprovalRequest.id == Event.entity_id)
        .where(Event.type.in_(get_args(ActivityType)))
        .order_by(Event.id.desc())
        .limit(ACTIVITY_LIMIT)
    )
    async with tenant_session(tenant_id) as db:
        rows = (await db.execute(query)).all()
    return [
        ActivityOut.model_validate(
            {
                "id": event.id,
                "type": event.type,
                "created_at": event.created_at,
                "agent": request.agent if request else None,
                "action_type": request.action_type if request else None,
                "target_label": request.target_label if request else None,
            }
        )
        for event, request in rows
    ]
