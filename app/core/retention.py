"""Erases personal data of received messages and prospects once their retention is over."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import String, cast, delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.elements import ColumnElement

from app.config import get_settings
from app.core import events
from app.db import global_session, tenant_session
from app.models import ApprovalRequest, Contact, Lead, SocialInteraction, Task, Tenant, ToolCall

ERASED = "Contenu effacé (durée de conservation dépassée)."
# Their journaled arguments or results quote what people wrote, or name them.
TOOLS_HOLDING_TEXTS = (
    "proposer_reponse",
    "maj_qualification",
    "lister_prospects",
    "creer_tache",
    "repondre",
)


async def _erase_copies(db: AsyncSession, expired: ColumnElement[bool]) -> None:
    """Who validated what and when is kept; the written texts are not."""
    ids = select(cast(SocialInteraction.id, String)).where(expired)
    await db.execute(
        update(ApprovalRequest)
        .where(ApprovalRequest.params["interaction_id"].astext.in_(ids))
        .values(draft=ERASED, final=None)
    )


async def _erase_interactions(db: AsyncSession, expired: ColumnElement[bool]) -> int:
    """A STOP stays honoured: only the identifier of its author is kept."""
    opted_out = SocialInteraction.escalation_reason == "opt_out"
    emptied = await db.scalars(
        update(SocialInteraction)
        .where(expired, opted_out, SocialInteraction.text != "")
        .values(text="", author_name=None, reply_draft=None)
        .returning(SocialInteraction.id)
    )
    deleted = await db.scalars(
        delete(SocialInteraction)
        .where(expired, SocialInteraction.escalation_reason.is_distinct_from("opt_out"))
        .returning(SocialInteraction.id)
    )
    return len(emptied.all()) + len(deleted.all())


async def _erase_prospects(db: AsyncSession, cutoff: ColumnElement[datetime]) -> int:
    """A prospect is kept as long as the person writes."""
    await db.execute(delete(Lead).where(Lead.last_activity_at < cutoff))
    deleted = await db.scalars(
        delete(Contact)
        .where(Contact.created_at < cutoff, Contact.id.not_in(select(Lead.contact_id)))
        .returning(Contact.id)
    )
    return len(deleted.all())


async def _purge_tenant(tenant_id: UUID) -> None:
    months = get_settings().conversation_retention_months
    cutoff = func.now() - func.make_interval(0, months)
    expired = SocialInteraction.received_at < cutoff
    async with tenant_session(tenant_id) as db:
        await _erase_copies(db, expired)
        # The journal of the model calls holds the proposed answers and qualifications.
        await db.execute(
            update(ToolCall)
            .where(
                ToolCall.name.in_(TOOLS_HOLDING_TEXTS),
                ToolCall.created_at < cutoff,
            )
            .values(args={}, result=None)
        )
        # A title may name a prospect.
        await db.execute(delete(Task).where(Task.created_at < cutoff))
        erased = {
            "interactions": await _erase_interactions(db, expired),
            "prospects": await _erase_prospects(db, cutoff),
        }
        if any(erased.values()):
            events.record(db, tenant_id, "retention.purged", "tenant", tenant_id, erased)


async def purge_expired_conversations() -> None:
    """Daily, one tenant at a time under RLS."""
    async with global_session() as db:
        tenant_ids = (await db.scalars(select(Tenant.id))).all()
    for tenant_id in tenant_ids:
        await _purge_tenant(tenant_id)
