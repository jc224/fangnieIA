"""Validation and publication of the TikTok videos.

Direct publication follows TikTok's sharing guidelines: the creator settings are read
again before sending, and the choices of the user are checked against them.
https://developers.tiktok.com/doc/content-sharing-guidelines (read on 2026-12-10)
"""

import logging
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import ColumnElement, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.connectors.base import CreatorInfo, VideoPost
from app.core import approvals, crypto, publication, storage
from app.core.errors import (
    NoTikTokConnected,
    PostNotEditable,
    PostNotFound,
    TikTokOptionsRefused,
    TikTokRefused,
    UnsupportedPlatform,
    VideoRequired,
)
from app.core.queue import enqueue
from app.core.social import get_video_publisher
from app.db import tenant_session
from app.models import MediaAsset, SocialAccount, SocialPost
from app.schemas.social import TIKTOK_CAPTION_MAX, TikTokOptions, TikTokSubmission

ACTION = "publish_tiktok"
# TikTok moderates after the upload; without an answer by then, the publication is a failure.
PROCESSING_LIMIT = timedelta(hours=24)

logger = logging.getLogger(__name__)
approvals.register_closer(ACTION)(publication.release)


async def _latest_account(db: AsyncSession) -> SocialAccount:
    query = (
        select(SocialAccount)
        .where(SocialAccount.platform == "tiktok")
        .order_by(SocialAccount.updated_at.desc())
        .limit(1)
    )
    account = await db.scalar(query)
    if account is None:
        raise NoTikTokConnected
    return account


async def _access_token(tenant_id: UUID, account_id: UUID | None) -> str:
    """A new token each time; the row lock keeps the rotating refresh token consistent."""
    async with tenant_session(tenant_id) as db:
        query = select(SocialAccount).where(SocialAccount.id == account_id).with_for_update()
        account = await db.scalar(query)
        if account is None or account.refresh_token_enc is None:
            raise NoTikTokConnected
        refresh_token = crypto.decrypt(account.refresh_token_enc)
        tokens = await get_video_publisher().refresh(refresh_token)
        await db.execute(
            update(SocialAccount)
            .where(SocialAccount.id == account.id)
            .values(
                access_token_enc=crypto.encrypt(tokens.access_token),
                refresh_token_enc=crypto.encrypt(tokens.refresh_token),
                token_expires_at=tokens.expires_at,
                updated_at=func.now(),
            )
        )
    return tokens.access_token


async def creator_info(tenant_id: UUID, account_id: UUID | None = None) -> CreatorInfo:
    if account_id is None:
        async with tenant_session(tenant_id) as db:
            account_id = (await _latest_account(db)).id
    token = await _access_token(tenant_id, account_id)
    return await get_video_publisher().creator_info(token)


def _refusal(options: TikTokOptions, creator: CreatorInfo, duration_s: int) -> str | None:
    """Why TikTok's rules forbid these choices, if they do."""
    private = options.privacy_level == "SELF_ONLY"
    refusals = {
        "Choisissez qui peut voir la vidéo.": options.privacy_level not in creator.privacy_options,
        "Application non auditée par TikTok : seul « Moi uniquement » est possible.": (
            not private and not get_settings().tiktok_audited
        ),
        "Les commentaires sont désactivés sur ce compte.": (
            options.allow_comment and creator.comment_disabled
        ),
        "Le duo est désactivé sur ce compte.": options.allow_duet and creator.duet_disabled,
        "Le collage est désactivé sur ce compte.": (
            options.allow_stitch and creator.stitch_disabled
        ),
        "Indiquez si la vidéo vous met en avant, un tiers, ou les deux.": (
            options.disclose != (options.your_brand or options.branded)
        ),
        "Un contenu de marque ne peut pas être privé.": options.branded and private,
        f"Vidéo trop longue : {creator.max_duration_s} secondes au plus sur ce compte.": (
            duration_s > creator.max_duration_s
        ),
    }
    return next((message for message, refused in refusals.items() if refused), None)


async def _check_direct(
    tenant_id: UUID, account_id: UUID | None, options: TikTokOptions, duration_s: int
) -> str:
    """Return the nickname of the account that will receive the video."""
    creator = await creator_info(tenant_id, account_id)
    refusal = _refusal(options, creator, duration_s)
    if refusal:
        raise TikTokOptionsRefused(refusal)
    return creator.nickname


def _check_caption(caption: str) -> None:
    if len(caption.encode("utf-16-le")) // 2 > TIKTOK_CAPTION_MAX:
        raise TikTokOptionsRefused(
            f"Légende trop longue : {TIKTOK_CAPTION_MAX} caractères au plus."
        )


async def _video(db: AsyncSession, post: SocialPost) -> MediaAsset:
    asset = await db.get(MediaAsset, post.media_id) if post.media_id else None
    if asset is None or asset.duration_s is None:
        raise VideoRequired
    return asset


async def _video_of(tenant_id: UUID, post_id: UUID) -> MediaAsset:
    async with tenant_session(tenant_id) as db:
        post = await db.get(SocialPost, post_id)
        if post is None:
            raise PostNotFound
        if post.platform != "tiktok":
            raise UnsupportedPlatform
        return await _video(db, post)


async def submit(tenant_id: UUID, post_id: UUID, submission: TikTokSubmission) -> SocialPost:
    """Ask for the validation of a video; nothing is sent here."""
    _check_caption(submission.caption)
    video = await _video_of(tenant_id, post_id)
    options = TikTokOptions.model_validate(
        submission.model_dump(include=set(TikTokOptions.model_fields))
    )
    nickname, account_id = "partage à la main", None
    if options.mode == "direct":
        async with tenant_session(tenant_id) as db:
            account_id = (await _latest_account(db)).id
        duration = video.duration_s or 0
        nickname = await _check_direct(tenant_id, account_id, options, duration)
    async with tenant_session(tenant_id) as db:
        await publication.reserve(db, post_id, account_id)
        post = await db.get_one(SocialPost, post_id)
        # The video must be the one that was just checked.
        if post.media_id != video.id:
            raise PostNotEditable
        post.text, post.call_to_action, post.hashtags = submission.caption, "", []
        post.scheduled_at = submission.scheduled_at or datetime.now(UTC)
        approval_id = await approvals.add_request(
            db,
            tenant_id,
            agent="social",
            action_type=ACTION,
            target_label=f"TikTok ({nickname}), le {post.scheduled_at:%d/%m à %H:%M}",
            draft=submission.caption,
            params={
                "post_id": str(post_id),
                "media_id": str(video.id),
                "options": options.model_dump(),
            },
        )
        await db.flush()
        await db.refresh(post)
    await enqueue("notify_approval_task", tenant_id, approval_id)
    return post


@approvals.register(ACTION)
async def _publish_approved(tenant_id: UUID, params: dict[str, Any], message: str) -> None:
    post_id = UUID(params["post_id"])
    async with tenant_session(tenant_id) as db:
        accepted = await db.scalar(
            update(SocialPost)
            .where(SocialPost.id == post_id, SocialPost.status == "pending_approval")
            .values(status="scheduled", message=message, tiktok_options=params["options"])
            .returning(SocialPost.id)
        )
    if accepted is None:
        raise PostNotEditable
    await deliver(tenant_id, post_id)


async def _send(tenant_id: UUID, post: SocialPost) -> str:
    """Upload the video, checked against the settings the creator has now."""
    if post.message is None or post.tiktok_options is None:
        raise PostNotEditable
    # The caption may have been edited during the validation.
    _check_caption(post.message)
    options = TikTokOptions.model_validate(post.tiktok_options)
    async with tenant_session(tenant_id) as db:
        video = await _video(db, post)
    await _check_direct(tenant_id, post.account_id, options, video.duration_s or 0)
    content = VideoPost(
        caption=post.message,
        privacy_level=options.privacy_level or "",
        allow_comment=options.allow_comment,
        allow_duet=options.allow_duet,
        allow_stitch=options.allow_stitch,
        your_brand=options.your_brand,
        branded=options.branded,
    )
    token = await _access_token(tenant_id, post.account_id)
    path = storage.path(video.storage_path)
    return await get_video_publisher().publish_video(token, path, video.mime, content)


def _reason(failure: Exception) -> str:
    return failure.code if isinstance(failure, TikTokRefused) else type(failure).__name__


async def deliver(tenant_id: UUID, post_id: UUID) -> None:
    """Send a due video once; a manual share waits for its owner instead."""
    async with tenant_session(tenant_id) as db:
        post = await db.get(SocialPost, post_id)
    if post is None or post.scheduled_at > datetime.now(UTC):
        return
    if (post.tiktok_options or {}).get("mode") != "direct":
        return
    claimed = await publication.claim(tenant_id, post_id)
    if claimed is None:
        return
    try:
        publish_id = await _send(tenant_id, claimed)
    except Exception as failure:
        await publication.fail(tenant_id, post_id, _reason(failure))
        raise
    await publication.change(tenant_id, post_id, "social_post.sent", external_post_id=publish_id)


async def _mark_published(tenant_id: UUID, post_id: UUID) -> bool:
    return await publication.change(
        tenant_id,
        post_id,
        "social_post.published",
        status="published",
        published_at=datetime.now(UTC),
    )


async def confirm_shared(tenant_id: UUID, post_id: UUID) -> SocialPost:
    """The owner of the phone says the validated video is on TikTok."""
    async with tenant_session(tenant_id) as db:
        post = await db.get(SocialPost, post_id)
    if post is None:
        raise PostNotFound
    manual = (post.tiktok_options or {}).get("mode") == "manual"
    if not manual or not await _mark_published(tenant_id, post_id):
        raise PostNotEditable
    async with tenant_session(tenant_id) as db:
        return await db.get_one(SocialPost, post_id)


async def _check_status(tenant_id: UUID, post: SocialPost) -> None:
    status, reason = "", None
    try:
        token = await _access_token(tenant_id, post.account_id)
        publish_id = post.external_post_id or ""
        status, reason = await get_video_publisher().video_status(token, publish_id)
    except Exception as failure:
        logger.warning("status of post %s unknown: %s", post.id, _reason(failure))
    if status == "PUBLISH_COMPLETE":
        await _mark_published(tenant_id, post.id)
    elif status == "FAILED":
        await publication.fail(tenant_id, post.id, reason or "Failed")
    elif post.attempted_at and post.attempted_at <= datetime.now(UTC) - PROCESSING_LIMIT:
        await publication.fail(tenant_id, post.id, "NotConfirmed")


async def _direct(tenant_id: UUID, *conditions: ColumnElement[bool]) -> Sequence[SocialPost]:
    query = select(SocialPost).where(
        SocialPost.status == "scheduled",
        SocialPost.platform == "tiktok",
        SocialPost.tiktok_options["mode"].astext == "direct",
        *conditions,
    )
    async with tenant_session(tenant_id) as db:
        return (await db.scalars(query)).all()


async def _publish_due(tenant_id: UUID) -> None:
    now = datetime.now(UTC)
    waiting = SocialPost.attempted_at.is_(None)
    for post in await _direct(tenant_id, waiting, SocialPost.scheduled_at <= now):
        try:
            await deliver(tenant_id, post.id)
        except Exception:
            # Already marked as failed and reported; the other videos must still go.
            logger.exception("publication of post %s failed", post.id)
    unsent = SocialPost.external_post_id.is_(None)
    stale = SocialPost.attempted_at <= now - publication.GRACE
    for post in await _direct(tenant_id, unsent, stale):
        await publication.fail(tenant_id, post.id, "Interrupted")
    for post in await _direct(tenant_id, SocialPost.external_post_id.is_not(None)):
        await _check_status(tenant_id, post)


async def publish_due() -> None:
    """Every five minutes: send the due videos and follow those TikTok is processing."""
    for tenant_id in await publication.active_tenants():
        await _publish_due(tenant_id)
