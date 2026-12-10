"""Business profile of a tenant and drafts of its editorial calendar."""

from collections.abc import Sequence
from datetime import UTC, date, datetime, time, timedelta
from uuid import UUID

from sqlalchemy import and_, or_, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import events
from app.core.errors import PostNotEditable, PostNotFound, WeekAlreadyPlanned
from app.db import global_session, tenant_session
from app.models import SocialPost, Tenant
from app.models.social import EDITABLE_STATUSES
from app.schemas.social import BusinessProfile

UPCOMING_LIMIT = 50


async def get_profile(tenant_id: UUID) -> BusinessProfile:
    # tenant is a global table: always filter on the identifier of the session.
    async with global_session() as db:
        stored = await db.scalar(select(Tenant.business_profile).where(Tenant.id == tenant_id))
    return BusinessProfile.model_validate(stored or {})


async def save_profile(tenant_id: UUID, profile: BusinessProfile) -> None:
    async with tenant_session(tenant_id) as db:
        await db.execute(
            update(Tenant)
            .where(Tenant.id == tenant_id)
            .values(business_profile=profile.model_dump())
        )
        events.record(db, tenant_id, "business_profile.updated", "tenant", tenant_id)


async def tenants_to_plan() -> Sequence[UUID]:
    """Active tenants that described their activity."""
    query = select(Tenant.id).where(
        Tenant.status == "active", Tenant.business_profile["activity"].astext != ""
    )
    async with global_session() as db:
        return (await db.scalars(query)).all()


async def _week_planned(db: AsyncSession, start: date) -> bool:
    query = select(SocialPost.id).where(SocialPost.week_of > start - timedelta(days=7)).limit(1)
    return await db.scalar(query) is not None


async def week_planned(tenant_id: UUID, start: date) -> bool:
    async with tenant_session(tenant_id) as db:
        return await _week_planned(db, start)


async def _add(db: AsyncSession, tenant_id: UUID, posts: list[SocialPost]) -> list[SocialPost]:
    db.add_all(posts)
    await db.flush()
    for post in posts:
        events.record(db, tenant_id, "social_post.drafted", "social_post", post.id)
        await db.refresh(post)
    return posts


async def save_week(tenant_id: UUID, start: date, posts: list[SocialPost]) -> list[SocialPost]:
    async with tenant_session(tenant_id) as db:
        # The button and the weekly job may run together: one of them must lose.
        await db.execute(
            text("SELECT pg_advisory_xact_lock(hashtext(:key))"), {"key": f"week:{tenant_id}"}
        )
        if await _week_planned(db, start):
            raise WeekAlreadyPlanned
        return await _add(db, tenant_id, posts)


async def save_post(tenant_id: UUID, post: SocialPost) -> SocialPost:
    async with tenant_session(tenant_id) as db:
        await _add(db, tenant_id, [post])
    return post


async def editable_video_post(tenant_id: UUID, post_id: UUID) -> SocialPost:
    async with tenant_session(tenant_id) as db:
        post = await db.get(SocialPost, post_id)
    if post is None:
        raise PostNotFound
    if post.platform != "tiktok" or post.status not in EDITABLE_STATUSES:
        raise PostNotEditable
    return post


async def save_caption(tenant_id: UUID, post_id: UUID, caption: str, hashtags: list[str]) -> None:
    async with tenant_session(tenant_id) as db:
        changed = await db.scalar(
            update(SocialPost)
            .where(SocialPost.id == post_id, SocialPost.status.in_(EDITABLE_STATUSES))
            .values(text=caption, call_to_action="", hashtags=hashtags)
            .returning(SocialPost.id)
        )
        if changed is None:
            raise PostNotEditable
        events.record(db, tenant_id, "social_post.caption_proposed", "social_post", post_id)


async def upcoming_posts(tenant_id: UUID) -> Sequence[SocialPost]:
    today = datetime.combine(datetime.now(UTC).date(), time.min, UTC)
    query = (
        select(SocialPost)
        .where(
            or_(
                SocialPost.scheduled_at >= today,
                # Still to be dealt with: failures, videos to share and imported drafts.
                SocialPost.status.in_(("failed", "scheduled")),
                and_(
                    SocialPost.platform == "tiktok",
                    SocialPost.media_id.is_not(None),
                    SocialPost.status.in_(EDITABLE_STATUSES),
                ),
            )
        )
        .order_by(SocialPost.scheduled_at)
        .limit(UPCOMING_LIMIT)
    )
    async with tenant_session(tenant_id) as db:
        return (await db.scalars(query)).all()
