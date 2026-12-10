import logging
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from fastapi.responses import FileResponse, RedirectResponse

from app.agents import social as agent
from app.config import get_settings
from app.core import inbound, media, publication, social, social_content, statistics
from app.core.claims import find_claims
from app.core.errors import AppError, InvalidPhoto, SocialAccountTaken
from app.core.social import Platform
from app.deps import Authenticated, CurrentUser, require_owner
from app.models import SocialPost
from app.schemas.social import (
    Authorization,
    BusinessProfile,
    DraftRequest,
    PostStatisticsOut,
    SocialAccountOut,
    SocialInteractionOut,
    SocialPostOut,
    StatisticsOut,
    Submission,
)

router = APIRouter(prefix="/social")
logger = logging.getLogger(__name__)

Owner = Annotated[CurrentUser, Depends(require_owner)]
BINARY_CONTENT = {"application/octet-stream": {"schema": {"type": "string", "format": "binary"}}}
BINARY_BODY = {"requestBody": {"required": True, "content": BINARY_CONTENT}}


async def present(tenant_id: UUID, *posts: SocialPost) -> list[SocialPostOut]:
    """Drafts are compared with the business profile each time they are read."""
    profile = await social_content.get_profile(tenant_id)
    presented = []
    for post in posts:
        draft = [post.text, post.call_to_action, " ".join(post.hashtags)]
        published = [post.message] if post.message else draft
        claims = find_claims(profile, *published, post.text_soussou)
        presented.append(SocialPostOut.from_model(post, claims))
    return presented


@router.get("/accounts")
async def list_social_accounts(user: Authenticated) -> list[SocialAccountOut]:
    accounts = await social.list_accounts(user.identity.tenant_id)
    return [SocialAccountOut.from_model(account) for account in accounts]


@router.get("/interactions")
async def list_social_interactions(user: Authenticated) -> list[SocialInteractionOut]:
    """Comments and messages received on the pages, the latest first."""
    tenant_id = user.identity.tenant_id
    profile = await social_content.get_profile(tenant_id)
    return [
        SocialInteractionOut.from_model(item, find_claims(profile, item.reply_draft or ""))
        for item in await inbound.list_interactions(tenant_id)
    ]


@router.get("/statistics")
async def read_social_statistics(user: Authenticated) -> StatisticsOut:
    reports = await statistics.report(user.identity.tenant_id)
    top, flop = statistics.week_ranking(reports)
    posts = [PostStatisticsOut.from_report(report) for report in reports]
    return StatisticsOut(posts=posts, top=top, flop=flop)


@router.get("/profile")
async def read_business_profile(user: Authenticated) -> BusinessProfile:
    return await social_content.get_profile(user.identity.tenant_id)


@router.put("/profile")
async def update_business_profile(profile: BusinessProfile, user: Owner) -> BusinessProfile:
    await social_content.save_profile(user.identity.tenant_id, profile)
    return profile


@router.get("/posts")
async def list_social_posts(user: Authenticated) -> list[SocialPostOut]:
    posts = await social_content.upcoming_posts(user.identity.tenant_id)
    return await present(user.identity.tenant_id, *posts)


@router.post("/posts")
async def draft_social_post(request: DraftRequest, user: Authenticated) -> SocialPostOut:
    post = await agent.draft_post(user.identity.tenant_id, request)
    [presented] = await present(user.identity.tenant_id, post)
    return presented


@router.post("/posts/{post_id}/submit")
async def submit_social_post(post_id: UUID, body: Submission, user: Authenticated) -> SocialPostOut:
    """Send to validation; the publication only happens once approved."""
    post = await publication.submit(user.identity.tenant_id, post_id, body.account_id)
    [presented] = await present(user.identity.tenant_id, post)
    return presented


@router.put("/posts/{post_id}/photo", openapi_extra=BINARY_BODY)
async def attach_social_photo(
    post_id: UUID, request: Request, user: Authenticated
) -> SocialPostOut:
    content = bytearray()
    async for chunk in request.stream():
        content += chunk
        if len(content) > media.MAX_PHOTO_BYTES:
            raise InvalidPhoto
    post = await media.attach_photo(user.identity.tenant_id, post_id, bytes(content))
    [presented] = await present(user.identity.tenant_id, post)
    return presented


@router.get(
    "/media/{media_id}", response_class=FileResponse, responses={200: {"content": BINARY_CONTENT}}
)
async def read_social_media(media_id: UUID, user: Authenticated) -> FileResponse:
    """FileResponse answers byte ranges, which video players on phones require."""
    file, mime = await media.media_file(user.identity.tenant_id, media_id)
    headers = {"X-Content-Type-Options": "nosniff", "Cache-Control": "private, max-age=3600"}
    return FileResponse(file, media_type=mime, headers=headers)


@router.post("/calendar")
async def generate_calendar(user: Authenticated) -> list[SocialPostOut]:
    posts = await agent.generate_week(user.identity.tenant_id, "social.week.manual")
    return await present(user.identity.tenant_id, *posts)


@router.post("/{platform}/connect")
async def connect_social_account(platform: Platform, user: Owner) -> Authorization:
    url = await social.start_connection(user.identity.tenant_id, platform)
    return Authorization(authorization_url=url)


@router.get("/{platform}/callback", response_class=RedirectResponse, include_in_schema=False)
async def social_callback(
    platform: Platform, user: Owner, state: str = "", code: str = ""
) -> RedirectResponse:
    """Where the social network sends the browser back; `code` is empty on refusal."""
    result = "ok"
    try:
        if not code:
            result = "echec"
        else:
            await social.finish_connection(user.identity.tenant_id, platform, code, state)
    except SocialAccountTaken:
        result = "prise"
    except AppError as failure:
        logger.warning("%s connection failed: %s", platform, type(failure).__name__)
        result = "echec"
    return RedirectResponse(f"{get_settings().app_base_url}/reseaux?connexion={result}", 303)
