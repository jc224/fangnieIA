"""Validation and publication of the Facebook posts, and the steps shared with TikTok.

A post is only sent by the executor of an approved request: it stores the approved
message, and the cron never sends anything else.
"""

import logging
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import ColumnElement, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import approvals, crypto, events, storage
from app.core.errors import (
    NoPageConnected,
    PageChoiceRequired,
    PostNotEditable,
    PostNotFound,
    UnsupportedPlatform,
)
from app.core.queue import enqueue
from app.core.social import get_page_publisher
from app.db import global_session, tenant_session
from app.models import MediaAsset, SocialAccount, SocialPost, Tenant
from app.models.social import EDITABLE_STATUSES

ACTION = "publish_facebook"
# Facebook schedules between 10 minutes and 30 days ahead; both bounds keep a margin.
MIN_LEAD = timedelta(minutes=11)
MAX_LEAD = timedelta(days=29)
# Delay before an unconfirmed publication is reported as failed.
GRACE = timedelta(minutes=15)

logger = logging.getLogger(__name__)


def compose(post: SocialPost) -> str:
    """The whole message, so that what is validated is exactly what is sent."""
    parts = (post.text, post.call_to_action, " ".join(post.hashtags))
    return "\n\n".join(part for part in parts if part)


async def _page(db: AsyncSession, account_id: UUID | None) -> SocialAccount:
    query = select(SocialAccount).where(SocialAccount.platform == "facebook")
    if account_id is not None:
        query = query.where(SocialAccount.id == account_id)
    pages = (await db.scalars(query)).all()
    if not pages:
        raise NoPageConnected
    if len(pages) > 1:
        raise PageChoiceRequired
    return pages[0]


async def reserve(db: AsyncSession, post_id: UUID, account_id: UUID | None) -> None:
    """Atomic, so that two submissions cannot create two requests."""
    reserved = await db.scalar(
        update(SocialPost)
        .where(SocialPost.id == post_id, SocialPost.status.in_(EDITABLE_STATUSES))
        .values(
            status="pending_approval",
            account_id=account_id,
            message=None,
            external_post_id=None,
            tiktok_options=None,
            attempted_at=None,
            published_at=None,
            error=None,
        )
        .returning(SocialPost.id)
    )
    if reserved is None:
        raise PostNotEditable


async def submit(tenant_id: UUID, post_id: UUID, account_id: UUID | None) -> SocialPost:
    """Ask for the validation of a publication; nothing is sent here."""
    async with tenant_session(tenant_id) as db:
        post = await db.get(SocialPost, post_id)
        if post is None:
            raise PostNotFound
        if post.platform != "facebook":
            raise UnsupportedPlatform
        page = await _page(db, account_id)
        await reserve(db, post_id, page.id)
        photo = " (avec photo)" if post.media_id else ""
        approval_id = await approvals.add_request(
            db,
            tenant_id,
            agent="social",
            action_type=ACTION,
            target_label=f"{page.name}, le {post.scheduled_at:%d/%m à %H:%M}{photo}",
            draft=compose(post),
            params={"post_id": str(post_id), "media_id": str(post.media_id or "") or None},
        )
        await db.refresh(post)
    await enqueue("notify_approval_task", tenant_id, approval_id)
    return post


@approvals.register_closer(ACTION)
async def release(db: AsyncSession, params: dict[str, Any], status: str) -> None:
    """A refused publication is marked so; an expired one is a draft again."""
    await db.execute(
        update(SocialPost)
        .where(SocialPost.id == UUID(params["post_id"]), SocialPost.status == "pending_approval")
        .values(status="rejected" if status == "rejected" else "draft")
    )


@approvals.register(ACTION)
async def _publish_approved(tenant_id: UUID, params: dict[str, Any], message: str) -> None:
    post_id = UUID(params["post_id"])
    async with tenant_session(tenant_id) as db:
        accepted = await db.scalar(
            update(SocialPost)
            .where(SocialPost.id == post_id, SocialPost.status == "pending_approval")
            .values(status="scheduled", message=message)
            .returning(SocialPost.id)
        )
    if accepted is None:
        raise PostNotEditable
    await deliver(tenant_id, post_id)


async def claim(tenant_id: UUID, post_id: UUID) -> SocialPost | None:
    """attempted_at marks the attempt: a message is never sent twice, even after a crash."""
    async with tenant_session(tenant_id) as db:
        claimed: SocialPost | None = await db.scalar(
            update(SocialPost)
            .where(
                SocialPost.id == post_id,
                SocialPost.status == "scheduled",
                SocialPost.attempted_at.is_(None),
            )
            .values(attempted_at=datetime.now(UTC))
            .returning(SocialPost)
        )
    return claimed


async def change(tenant_id: UUID, post_id: UUID, event: str, **values: Any) -> bool:
    """Only a scheduled post moves on, so that a result is recorded and reported once."""
    async with tenant_session(tenant_id) as db:
        changed = await db.scalar(
            update(SocialPost)
            .where(SocialPost.id == post_id, SocialPost.status == "scheduled")
            .values(**values)
            .returning(SocialPost.id)
        )
        if changed is not None:
            events.record(db, tenant_id, event, "social_post", post_id)
    return changed is not None


async def fail(tenant_id: UUID, post_id: UUID, error: str) -> None:
    if await change(tenant_id, post_id, "social_post.failed", status="failed", error=error):
        await enqueue("notify_publication_failure_task", tenant_id, post_id)


async def _send(tenant_id: UUID, post: SocialPost, when: datetime | None) -> str:
    async with tenant_session(tenant_id) as db:
        page = await db.get(SocialAccount, post.account_id)
        asset = await db.get(MediaAsset, post.media_id) if post.media_id else None
    if page is None or post.message is None:
        raise NoPageConnected
    photo = (storage.read(asset.storage_path), asset.mime) if asset else None
    token = crypto.decrypt(page.access_token_enc)
    return await get_page_publisher().publish_post(
        page.external_id, token, post.message, photo, when
    )


async def deliver(tenant_id: UUID, post_id: UUID) -> None:
    """Publish now, schedule on Facebook, or leave the post to the cron."""
    async with tenant_session(tenant_id) as db:
        post = await db.get(SocialPost, post_id)
    if post is None or post.platform != "facebook":
        return
    lead = post.scheduled_at - datetime.now(UTC)
    if lead > MAX_LEAD or timedelta() < lead < MIN_LEAD:
        return
    claimed = await claim(tenant_id, post_id)
    if claimed is None:
        return
    when = claimed.scheduled_at if lead >= MIN_LEAD else None
    try:
        external_id = await _send(tenant_id, claimed, when)
    except Exception as failure:
        await fail(tenant_id, post_id, type(failure).__name__)
        raise
    values: dict[str, Any] = {"external_post_id": external_id}
    if when is None:
        values |= {"status": "published", "published_at": datetime.now(UTC)}
    event = "social_post.published" if when is None else "social_post.scheduled"
    await change(tenant_id, post_id, event, **values)


async def _is_online(tenant_id: UUID, post: SocialPost) -> bool:
    try:
        async with tenant_session(tenant_id) as db:
            page = await db.get(SocialAccount, post.account_id)
        if page is None or post.external_post_id is None:
            return False
        return await get_page_publisher().is_published(
            post.external_post_id,
            crypto.decrypt(page.access_token_enc),
            photo=post.media_id is not None,
        )
    except Exception:
        logger.exception("publication of post %s could not be checked", post.id)
        return False


async def _confirm(tenant_id: UUID, post: SocialPost) -> None:
    """Check that a post Facebook had to publish by itself is online."""
    if await _is_online(tenant_id, post):
        await change(
            tenant_id,
            post.id,
            "social_post.published",
            status="published",
            published_at=post.scheduled_at,
        )
    elif post.scheduled_at <= datetime.now(UTC) - GRACE:
        await fail(tenant_id, post.id, "NotConfirmed")


async def _scheduled(tenant_id: UUID, *conditions: ColumnElement[bool]) -> Sequence[SocialPost]:
    query = select(SocialPost).where(
        SocialPost.status == "scheduled", SocialPost.platform == "facebook", *conditions
    )
    async with tenant_session(tenant_id) as db:
        return (await db.scalars(query)).all()


async def _publish_due(tenant_id: UUID) -> None:
    now = datetime.now(UTC)
    waiting = SocialPost.attempted_at.is_(None)
    for post in await _scheduled(tenant_id, waiting, SocialPost.scheduled_at <= now + MAX_LEAD):
        try:
            await deliver(tenant_id, post.id)
        except Exception:
            # Already marked as failed and reported; the other posts must still go.
            logger.exception("publication of post %s failed", post.id)
    unsent = SocialPost.external_post_id.is_(None)
    for post in await _scheduled(tenant_id, unsent, SocialPost.attempted_at <= now - GRACE):
        await fail(tenant_id, post.id, "Interrupted")
    sent = SocialPost.external_post_id.is_not(None)
    for post in await _scheduled(tenant_id, sent, SocialPost.scheduled_at <= now):
        await _confirm(tenant_id, post)


async def active_tenants() -> Sequence[UUID]:
    async with global_session() as db:
        return (await db.scalars(select(Tenant.id).where(Tenant.status == "active"))).all()


async def publish_due() -> None:
    """Every five minutes, one tenant at a time under RLS."""
    for tenant_id in await active_tenants():
        await _publish_due(tenant_id)
