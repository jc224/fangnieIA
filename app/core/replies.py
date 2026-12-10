"""Answers to comments and messages: nothing leaves without an approved request.

An answer only goes to the person who wrote first. A Messenger answer is only sent
within the standard messaging window, 24 hours after their last message. A new
prospect who commented may be invited once, in private, within 7 days.
"""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.connectors.whatsapp import get_whatsapp
from app.core import approvals, crypto, events, followups, leads
from app.core.queue import enqueue
from app.core.social import get_page_responder
from app.db import tenant_session
from app.models import SocialAccount, SocialInteraction
from app.schemas.leads import Qualification

REPLY_COMMENT = "reply_comment"
REPLY_MESSAGE = "reply_message"
HIDE_COMMENT = "hide_comment"
PRIVATE_REPLY = "send_private_reply"
MESSAGING_WINDOW = timedelta(hours=24)
PRIVATE_REPLY_WINDOW = timedelta(days=7)
# Keeps a request approved at the last moment from leaving after the window.
WINDOW_MARGIN = timedelta(minutes=5)
OPEN_STATUSES = ("draft_ready", "escalated")
WELCOME = (
    "Vous échangez avec un assistant IA. Chaque réponse est relue par une "
    "personne de notre équipe ; pour lui parler directement, demandez-le ici."
)
INVITATION = (
    f"{WELCOME}\n\nMerci pour votre commentaire. Souhaitez-vous que nous en parlions ici, "
    "en privé ? Dites-nous ce qui vous intéresse."
)


class ReplyNotAllowed(Exception):
    """The answer may not leave any more."""


@dataclass(frozen=True)
class Outcome:
    """What was decided about a new interaction."""

    intent: str | None = None
    urgency: str = "normal"
    confidence: float | None = None
    # Set when a human has to take over, even if an action is proposed.
    reason: str | None = None
    action: str | None = None
    draft: str | None = None
    prospect: bool = False
    # Set when the sales agent wrote the draft.
    qualification: Qualification | None = None


def window_end(received_at: datetime) -> datetime:
    return received_at + MESSAGING_WINDOW - WINDOW_MARGIN


async def has_opted_out(db: AsyncSession, author_id: str) -> bool:
    query = select(SocialInteraction.id).where(
        SocialInteraction.author_external_id.in_(await leads.identities(db, author_id)),
        SocialInteraction.escalation_reason == "opt_out",
    )
    return await db.scalar(query.limit(1)) is not None


async def with_welcome(db: AsyncSession, item: SocialInteraction, draft: str) -> str:
    """Added to the draft, so validated, until a private answer has reached the person."""
    if item.kind == "comment":
        return draft
    answered = select(SocialInteraction.id).where(
        SocialInteraction.kind == item.kind,
        SocialInteraction.account_id == item.account_id,
        SocialInteraction.author_external_id == item.author_external_id,
        SocialInteraction.status == "replied",
    )
    if await db.scalar(answered.limit(1)) is not None:
        return draft
    return f"{WELCOME}\n\n{draft}"


async def _request(
    db: AsyncSession, item: SocialInteraction, action: str, draft: str, agent: str = "social"
) -> UUID:
    page: str | None = "WhatsApp"
    if item.account_id is not None:
        name = select(SocialAccount.name).where(SocialAccount.id == item.account_id)
        page = await db.scalar(name)
    public = "commentaire" if item.kind == "comment" else "message privé"
    kind = "invitation en privé" if action == PRIVATE_REPLY else public
    expires_at = None
    window = {REPLY_MESSAGE: MESSAGING_WINDOW, PRIVATE_REPLY: PRIVATE_REPLY_WINDOW}.get(action)
    if window:
        end = item.received_at + window - WINDOW_MARGIN
        expires_at = min(end, datetime.now(UTC) + timedelta(hours=24))
    return await approvals.add_request(
        db,
        item.tenant_id,
        agent=agent,
        action_type=action,
        # No name here: this label is copied into notifications.
        target_label=f"{page} : {kind}",
        draft=draft,
        params={"interaction_id": str(item.id)},
        expires_at=expires_at,
    )


async def _prospect(db: AsyncSession, item: SocialInteraction, interested: bool) -> UUID | None:
    """Create or refresh the prospect; return the private invitation to validate, if any."""
    await leads.record_activity(db, item.author_external_id)
    if not interested or not await leads.create_lead(db, item) or item.kind != "comment":
        return None
    return await _request(db, item, PRIVATE_REPLY, INVITATION)


async def settle(tenant_id: UUID, interaction_id: UUID, outcome: Outcome) -> None:
    """Record the decision and ask for validation, only once per interaction."""
    requested: list[UUID | None] = []
    async with tenant_session(tenant_id) as db:
        item = await db.scalar(
            update(SocialInteraction)
            .where(SocialInteraction.id == interaction_id, SocialInteraction.status == "new")
            .values(
                status="escalated" if outcome.reason else "draft_ready",
                intent=outcome.intent,
                urgency=outcome.urgency,
                confidence=outcome.confidence,
                escalation_reason=outcome.reason,
                reply_draft=None if outcome.action == HIDE_COMMENT else outcome.draft,
            )
            .returning(SocialInteraction)
        )
        if item is None:
            return
        if outcome.action and outcome.draft:
            agent = "sales" if outcome.qualification else "social"
            requested.append(await _request(db, item, outcome.action, outcome.draft, agent))
        requested.append(await _prospect(db, item, outcome.prospect))
        if outcome.qualification:
            await leads.apply_qualification(db, item.author_external_id, outcome.qualification)
        if outcome.reason:
            details = {"reason": outcome.reason, "intent": outcome.intent}
            events.record(
                db,
                tenant_id,
                "interaction.escalated",
                "social_interaction",
                interaction_id,
                details,
            )
    for approval_id in filter(None, requested):
        await enqueue("notify_approval_task", tenant_id, approval_id)
    if outcome.reason:
        await enqueue("notify_escalation_task", tenant_id)


async def _claim(tenant_id: UUID, interaction_id: UUID) -> SocialInteraction:
    """attempted_at marks the attempt: an answer is never sent twice, even after a crash."""
    async with tenant_session(tenant_id) as db:
        item: SocialInteraction | None = await db.scalar(
            update(SocialInteraction)
            .where(
                SocialInteraction.id == interaction_id,
                SocialInteraction.status.in_(OPEN_STATUSES),
                SocialInteraction.attempted_at.is_(None),
            )
            .values(attempted_at=func.now())
            .returning(SocialInteraction)
        )
    if item is None:
        raise ReplyNotAllowed
    return item


async def _check_window(db: AsyncSession, item: SocialInteraction) -> None:
    last = await db.scalar(
        select(func.max(SocialInteraction.received_at)).where(
            SocialInteraction.kind == item.kind,
            SocialInteraction.account_id == item.account_id,
            SocialInteraction.author_external_id == item.author_external_id,
        )
    )
    if last is None or window_end(last) <= datetime.now(UTC):
        raise ReplyNotAllowed


async def _send(tenant_id: UUID, action: str, item: SocialInteraction, text: str) -> None:
    async with tenant_session(tenant_id) as db:
        page = await db.get(SocialAccount, item.account_id) if item.account_id else None
        if action != HIDE_COMMENT and await has_opted_out(db, item.author_external_id):
            raise ReplyNotAllowed
        if action == REPLY_MESSAGE:
            await _check_window(db, item)
    if item.kind == "whatsapp":
        await get_whatsapp().send_message(item.author_external_id, text)
        return
    if page is None:
        raise ReplyNotAllowed
    token = crypto.decrypt(page.access_token_enc)
    responder = get_page_responder()
    if action == REPLY_COMMENT:
        await responder.reply_to_comment(item.external_id, token, text)
    elif action == HIDE_COMMENT:
        await responder.hide_comment(item.external_id, token)
    else:
        await responder.send_message(page.external_id, token, item.author_external_id, text)


async def _finish(tenant_id: UUID, interaction_id: UUID, event: str, **values: Any) -> None:
    async with tenant_session(tenant_id) as db:
        await db.execute(
            update(SocialInteraction).where(SocialInteraction.id == interaction_id).values(**values)
        )
        events.record(db, tenant_id, event, "social_interaction", interaction_id)


async def _execute(tenant_id: UUID, action: str, params: dict[str, Any], text: str) -> None:
    interaction_id = UUID(params["interaction_id"])
    item = await _claim(tenant_id, interaction_id)
    try:
        await _send(tenant_id, action, item, text)
    except Exception:
        await _finish(
            tenant_id,
            interaction_id,
            "interaction.failed",
            status="escalated",
            escalation_reason=item.escalation_reason or "send_failed",
        )
        await enqueue("notify_escalation_task", tenant_id)
        raise
    if action == HIDE_COMMENT:
        await _finish(tenant_id, interaction_id, "interaction.hidden", status="hidden")
    else:
        await _finish(
            tenant_id, interaction_id, "interaction.replied", status="replied", reply_draft=text
        )
    if action == REPLY_MESSAGE:
        async with tenant_session(tenant_id) as db:
            await leads.mark_contacted(db, item.author_external_id)
            await followups.plan(db, item)


async def _close(db: AsyncSession, params: dict[str, Any], status: str) -> None:
    """A refused answer drops the interaction; an expired one goes to a human."""
    values: dict[str, Any] = {"status": "ignored"}
    if status == "expired":
        values = {"status": "escalated", "escalation_reason": "expired"}
    await db.execute(
        update(SocialInteraction)
        .where(
            SocialInteraction.id == UUID(params["interaction_id"]),
            SocialInteraction.status == "draft_ready",
        )
        .values(**values)
    )


@approvals.register(PRIVATE_REPLY)
async def _invite(tenant_id: UUID, params: dict[str, Any], text: str) -> None:
    """The only private message that may follow a comment; its request runs once."""
    interaction_id = UUID(params["interaction_id"])
    async with tenant_session(tenant_id) as db:
        item = await db.get(SocialInteraction, interaction_id)
        if item is None or await has_opted_out(db, item.author_external_id):
            raise ReplyNotAllowed
        page = await db.get(SocialAccount, item.account_id)
    end = item.received_at + PRIVATE_REPLY_WINDOW - WINDOW_MARGIN
    if page is None or end <= datetime.now(UTC):
        raise ReplyNotAllowed
    token = crypto.decrypt(page.access_token_enc)
    messenger_id = await get_page_responder().send_private_reply(
        page.external_id, token, item.external_id, text
    )
    async with tenant_session(tenant_id) as db:
        if messenger_id:
            await leads.link_messenger(db, item.author_external_id, messenger_id)
        await leads.mark_contacted(db, item.author_external_id)
        events.record(db, tenant_id, "lead.contacted", "social_interaction", interaction_id)


def _register(action: str) -> None:
    async def execute(tenant_id: UUID, params: dict[str, Any], text: str) -> None:
        await _execute(tenant_id, action, params, text)

    approvals.register(action)(execute)
    approvals.register_closer(action)(_close)


for _action in (REPLY_COMMENT, REPLY_MESSAGE, HIDE_COMMENT):
    _register(_action)
