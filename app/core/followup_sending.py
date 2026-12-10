"""Due follow-ups become approval requests; only an approved one is sent.

Within 24 h of the person's last message the text is free and may be edited. After that,
WhatsApp only accepts a template approved by Meta, sent as it is, and Messenger nothing.
Templates only exist in the fake connector until they are submitted to Meta.
"""

from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.connectors.whatsapp import get_whatsapp
from app.core import approvals, crypto, events, followups, replies
from app.core.queue import enqueue
from app.core.social import get_page_responder
from app.db import global_session, tenant_session
from app.models import FollowUp, SocialAccount, SocialInteraction, Tenant

SEND_FOLLOW_UP = "send_follow_up"
STOP_HINT = "Répondez STOP pour ne plus recevoir de messages."
TEXTS = {
    "d1": "Bonjour, avez-vous une question sur notre dernier message ? Nous sommes là.",
    "d3": "Bonjour, nous restons disponibles pour avancer sur votre projet. "
    "Souhaitez-vous qu'on en parle ?",
    "d7": "Bonjour, nous revenons vers vous une dernière fois au sujet de votre projet. "
    "Écrivez-nous quand vous le souhaitez.",
}
TEMPLATES = {step: f"fangnie_relance_{step}" for step in TEXTS}


def _body(step: str) -> str:
    return f"{TEXTS[step]}\n\n{STOP_HINT}"


async def _blocked(db: AsyncSession, item: SocialInteraction) -> str | None:
    """Why nothing may be sent to this person any more, if so."""
    if await replies.has_opted_out(db, item.author_external_id):
        return "opt_out"
    if await followups.has_written_since(db, item):
        return "answered"
    return None


async def _request(db: AsyncSession, follow_up: FollowUp, item: SocialInteraction) -> UUID | None:
    reason = await _blocked(db, item)
    if reason:
        await followups.cancel(db, item.author_external_id, reason)
        return None
    params = {"interaction_id": str(item.id), "follow_up_id": str(follow_up.id)}
    now, window_end = datetime.now(UTC), replies.window_end(item.received_at)
    expires_at = None
    if window_end > now:
        expires_at = min(window_end, now + timedelta(hours=24))
    elif item.kind == "whatsapp":
        params["template"] = TEMPLATES[follow_up.step]
    else:
        follow_up.status = "cancelled"
        details = {"reason": "window_closed"}
        events.record(db, item.tenant_id, "follow_up.cancelled", "follow_up", follow_up.id, details)
        return None
    page: str | None = "WhatsApp"
    if item.account_id is not None:
        name = select(SocialAccount.name).where(SocialAccount.id == item.account_id)
        page = await db.scalar(name)
    follow_up.status = "pending_approval"
    follow_up.approval_id = await approvals.add_request(
        db,
        item.tenant_id,
        agent="sales",
        action_type=SEND_FOLLOW_UP,
        # No name here: this label is copied into notifications.
        target_label=f"{page} : relance J+{follow_up.step[1:]}",
        draft=_body(follow_up.step),
        params=params,
        expires_at=expires_at,
    )
    return follow_up.approval_id


async def _prepare_tenant(tenant_id: UUID) -> None:
    query = (
        select(FollowUp, SocialInteraction)
        .join(SocialInteraction, SocialInteraction.id == FollowUp.interaction_id)
        .where(FollowUp.status == "planned", FollowUp.due_at <= func.now())
        .order_by(FollowUp.due_at)
        .with_for_update(of=FollowUp, skip_locked=True)
    )
    requested = []
    async with tenant_session(tenant_id) as db:
        # After a pause of the worker, only the latest due step of a prospect is proposed.
        due: dict[UUID, tuple[FollowUp, SocialInteraction]] = {}
        for follow_up, item in (await db.execute(query)).all():
            if follow_up.lead_id in due:
                due[follow_up.lead_id][0].status = "cancelled"
            due[follow_up.lead_id] = (follow_up, item)
        for follow_up, item in due.values():
            requested.append(await _request(db, follow_up, item))
    for approval_id in filter(None, requested):
        await enqueue("notify_approval_task", tenant_id, approval_id)


async def prepare_due() -> None:
    """Every few minutes, one tenant at a time under RLS."""
    async with global_session() as db:
        tenant_ids = (await db.scalars(select(Tenant.id))).all()
    for tenant_id in tenant_ids:
        await _prepare_tenant(tenant_id)


async def _send(tenant_id: UUID, follow_up_id: UUID, template: str | None, text: str) -> None:
    query = (
        select(FollowUp.step, SocialInteraction)
        .join(SocialInteraction, SocialInteraction.id == FollowUp.interaction_id)
        .where(FollowUp.id == follow_up_id, FollowUp.status == "pending_approval")
    )
    async with tenant_session(tenant_id) as db:
        found = (await db.execute(query)).one_or_none()
        if found is None:
            raise replies.ReplyNotAllowed
        step, item = found
        page = await db.get(SocialAccount, item.account_id) if item.account_id else None
        if await _blocked(db, item):
            raise replies.ReplyNotAllowed
    if template is not None:
        if text != _body(step):
            raise replies.ReplyNotAllowed
        await get_whatsapp().send_template(item.author_external_id, template)
    elif replies.window_end(item.received_at) <= datetime.now(UTC):
        raise replies.ReplyNotAllowed
    elif item.kind == "whatsapp":
        await get_whatsapp().send_message(item.author_external_id, text)
    elif page is not None:
        token = crypto.decrypt(page.access_token_enc)
        responder = get_page_responder()
        await responder.send_message(page.external_id, token, item.author_external_id, text)
    else:
        raise replies.ReplyNotAllowed


async def _finish(db: AsyncSession, follow_up_id: UUID, status: str) -> None:
    """A follow-up already cancelled stays so."""
    tenant_id = await db.scalar(
        update(FollowUp)
        .where(FollowUp.id == follow_up_id, FollowUp.status == "pending_approval")
        .values(status=status)
        .returning(FollowUp.tenant_id)
    )
    if tenant_id is not None:
        events.record(db, tenant_id, f"follow_up.{status}", "follow_up", follow_up_id)


@approvals.register(SEND_FOLLOW_UP)
async def _execute(tenant_id: UUID, params: dict[str, Any], text: str) -> None:
    follow_up_id = UUID(params["follow_up_id"])
    status = "failed"
    try:
        await _send(tenant_id, follow_up_id, params.get("template"), text)
        status = "sent"
    finally:
        async with tenant_session(tenant_id) as db:
            await _finish(db, follow_up_id, status)


@approvals.register_closer(SEND_FOLLOW_UP)
async def _close(db: AsyncSession, params: dict[str, Any], status: str) -> None:
    """A refused or expired follow-up is dropped; the later steps stay planned."""
    await _finish(db, UUID(params["follow_up_id"]), "cancelled")
