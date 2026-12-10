"""Import of the videos and their publication on TikTok."""

from dataclasses import asdict
from uuid import UUID

from fastapi import APIRouter, Request

from app.agents import social as agent
from app.api.v1.social import BINARY_BODY, present
from app.config import get_settings
from app.core import tiktok_publication, videos
from app.deps import Authenticated
from app.schemas.social import (
    CaptionRequest,
    CreatorInfoOut,
    SocialPostOut,
    TikTokSettings,
    TikTokSubmission,
)

router = APIRouter(prefix="/social")


@router.get("/tiktok/settings")
async def read_tiktok_settings(user: Authenticated) -> TikTokSettings:
    settings = get_settings()
    return TikTokSettings(audited=settings.tiktok_audited, video_max_mb=settings.video_max_mb)


@router.get("/tiktok/creator")
async def read_tiktok_creator(user: Authenticated) -> CreatorInfoOut:
    """Read from TikTok each time the publication screen is opened."""
    creator = await tiktok_publication.creator_info(user.identity.tenant_id)
    return CreatorInfoOut.model_validate(asdict(creator))


@router.post("/videos", openapi_extra=BINARY_BODY)
async def import_social_video(
    request: Request, user: Authenticated, post_id: UUID | None = None
) -> SocialPostOut:
    """The body is the file itself; it creates a draft unless one is given."""
    tenant_id = user.identity.tenant_id
    post = await videos.import_video(tenant_id, post_id, request.stream())
    [presented] = await present(tenant_id, post)
    return presented


@router.post("/posts/{post_id}/caption")
async def propose_video_caption(
    post_id: UUID, body: CaptionRequest, user: Authenticated
) -> SocialPostOut:
    tenant_id = user.identity.tenant_id
    post = await agent.caption_video(tenant_id, post_id, body.description)
    [presented] = await present(tenant_id, post)
    return presented


@router.post("/posts/{post_id}/tiktok")
async def submit_tiktok_video(
    post_id: UUID, body: TikTokSubmission, user: Authenticated
) -> SocialPostOut:
    """Send to validation; the video only leaves once approved."""
    tenant_id = user.identity.tenant_id
    post = await tiktok_publication.submit(tenant_id, post_id, body)
    [presented] = await present(tenant_id, post)
    return presented


@router.post("/posts/{post_id}/shared")
async def confirm_tiktok_share(post_id: UUID, user: Authenticated) -> SocialPostOut:
    tenant_id = user.identity.tenant_id
    post = await tiktok_publication.confirm_shared(tenant_id, post_id)
    [presented] = await present(tenant_id, post)
    return presented
