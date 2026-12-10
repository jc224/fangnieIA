"""Daily statistics of the publications, as measured by the network."""

import logging
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert

from app.core import crypto
from app.core.social import get_page_statistics
from app.db import global_session, tenant_session
from app.models import Lead, PostMetric, SocialAccount, SocialInteraction, SocialPost, Tenant

# Older publications hardly move any more and would cost calls every day.
COLLECTED_FOR = timedelta(days=90)
WEEK = timedelta(days=7)
RANKED = 3
LIST_LIMIT = 50

logger = logging.getLogger(__name__)


async def _collect_post(tenant_id: UUID, post: SocialPost, page: SocialAccount) -> None:
    found = await get_page_statistics().post_statistics(
        str(post.external_post_id),
        crypto.decrypt(page.access_token_enc),
        photo=post.media_id is not None,
    )
    values = asdict(found)
    story_id = values.pop("story_id")
    statement = insert(PostMetric).values(
        tenant_id=tenant_id, post_id=post.id, captured_on=datetime.now(UTC).date(), **values
    )
    async with tenant_session(tenant_id) as db:
        await db.execute(
            statement.on_conflict_do_update(
                index_elements=["post_id", "captured_on"],
                set_={**values, "updated_at": func.now()},
            )
        )
        await db.execute(
            update(SocialPost).where(SocialPost.id == post.id).values(story_id=story_id)
        )


async def _collect_tenant(tenant_id: UUID) -> None:
    query = (
        select(SocialPost, SocialAccount)
        .join(SocialAccount, SocialAccount.id == SocialPost.account_id)
        .where(
            SocialPost.status == "published",
            SocialPost.platform == "facebook",
            SocialPost.published_at >= datetime.now(UTC) - COLLECTED_FOR,
        )
    )
    async with tenant_session(tenant_id) as db:
        published = (await db.execute(query)).all()
    for post, page in published:
        try:
            await _collect_post(tenant_id, post, page)
        except Exception as failure:
            logger.warning("statistics of post %s failed: %s", post.id, type(failure).__name__)


async def collect() -> None:
    """Daily, one tenant at a time under RLS."""
    async with global_session() as db:
        tenant_ids = (await db.scalars(select(Tenant.id).where(Tenant.status == "active"))).all()
    for tenant_id in tenant_ids:
        await _collect_tenant(tenant_id)


@dataclass(frozen=True)
class PostReport:
    post: SocialPost
    metric: PostMetric
    prospects: int

    @property
    def interactions(self) -> int:
        metric = self.metric
        return metric.reactions + metric.comments + metric.shares + (metric.clicks or 0)


async def report(tenant_id: UUID) -> Sequence[PostReport]:
    """The latest publications with their most recent statistics."""
    prospects = (
        select(func.count(Lead.id))
        .join(SocialInteraction, SocialInteraction.id == Lead.source_interaction_id)
        .where(SocialInteraction.post_external_id == SocialPost.story_id)
        .correlate(SocialPost)
        .scalar_subquery()
    )
    latest = (
        select(PostMetric.id)
        .distinct(PostMetric.post_id)
        .order_by(PostMetric.post_id, PostMetric.captured_on.desc())
    )
    query = (
        select(SocialPost, PostMetric, prospects)
        .join(PostMetric, PostMetric.post_id == SocialPost.id)
        .where(PostMetric.id.in_(latest))
        .order_by(SocialPost.published_at.desc())
        .limit(LIST_LIMIT)
    )
    async with tenant_session(tenant_id) as db:
        return [PostReport(*row) for row in await db.execute(query)]


def week_ranking(reports: Sequence[PostReport]) -> tuple[list[UUID], list[UUID]]:
    """Best and weakest publications of the last 7 days; a post is never in both."""
    since = datetime.now(UTC) - WEEK
    week = [r for r in reports if r.post.published_at and r.post.published_at >= since]
    ranked = sorted(week, key=lambda r: (r.interactions, r.metric.reach or 0), reverse=True)
    top, rest = ranked[:RANKED], ranked[RANKED:]
    return [r.post.id for r in top], [r.post.id for r in rest[::-1][:RANKED]]
