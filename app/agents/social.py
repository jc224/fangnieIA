"""Social agent: publications and answers, as drafts only."""

from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID

from app.agents.base import run_agent
from app.agents.tools.inbound_tools import proposer_reponse
from app.agents.tools.social_tools import (
    proposer_calendrier,
    proposer_legende,
    rediger_publication,
)
from app.core import social_content
from app.core.errors import ProfileIncomplete, WeekAlreadyPlanned
from app.models import SocialPost
from app.schemas.social import BusinessProfile, DraftRequest

AGENT = "social"
SYSTEM_PROMPT = (Path(__file__).parent / "prompts" / "social.md").read_text(encoding="utf-8")
REPLY_PROMPT = (Path(__file__).parent / "prompts" / "reply.md").read_text(encoding="utf-8")
# Thinking and the eight publications share this limit.
WEEK_MAX_TOKENS = 16_000


async def _profile(tenant_id: UUID) -> BusinessProfile:
    profile = await social_content.get_profile(tenant_id)
    if not profile.activity.strip():
        raise ProfileIncomplete
    return profile


def _context(profile: BusinessProfile) -> str:
    return f"Profil de l'entreprise (JSON) :\n{profile.model_dump_json()}"


def draft_prompt(profile: BusinessProfile, request: DraftRequest) -> str:
    return (
        f"{_context(profile)}\n\nRédige une publication. Réseau : {request.platform}. "
        f"Thème : {request.theme}. Ton : {request.tone}."
    )


def caption_prompt(profile: BusinessProfile, description: str) -> str:
    return (
        f"{_context(profile)}\n\nPropose la légende et les hashtags d'une vidéo TikTok. "
        f"Description de la vidéo donnée par l'utilisateur :\n{description}"
    )


def reply_prompt(profile: BusinessProfile, received: str) -> str:
    return f"{_context(profile)}\n\n{received}"


async def generate_week(tenant_id: UUID, trigger: str) -> list[SocialPost]:
    """Plan the seven days that start tomorrow, which is next week on Sunday evening."""
    profile = await _profile(tenant_id)
    start = datetime.now(UTC).date() + timedelta(days=1)
    if await social_content.week_planned(tenant_id, start):
        raise WeekAlreadyPlanned
    saved: list[SocialPost] = []
    days = ", ".join((start + timedelta(days=offset)).isoformat() for offset in range(7))
    await run_agent(
        tenant_id,
        agent=AGENT,
        trigger=trigger,
        system=SYSTEM_PROMPT,
        prompt=f"{_context(profile)}\n\nPropose la semaine éditoriale. Dates possibles : {days}.",
        tool=proposer_calendrier(tenant_id, profile, start, saved),
        max_tokens=WEEK_MAX_TOKENS,
    )
    return sorted(saved, key=lambda post: post.scheduled_at)


async def draft_post(tenant_id: UUID, request: DraftRequest) -> SocialPost:
    profile = await _profile(tenant_id)
    saved: list[SocialPost] = []
    await run_agent(
        tenant_id,
        agent=AGENT,
        trigger="social.draft",
        system=SYSTEM_PROMPT,
        prompt=draft_prompt(profile, request),
        tool=rediger_publication(tenant_id, profile, request, saved),
        writer=request.careful,
    )
    return saved[0]


async def caption_video(tenant_id: UUID, post_id: UUID, description: str) -> SocialPost:
    """The model does not see the video: it writes from the description given."""
    profile = await _profile(tenant_id)
    await social_content.editable_video_post(tenant_id, post_id)
    await run_agent(
        tenant_id,
        agent=AGENT,
        trigger="social.caption",
        system=SYSTEM_PROMPT,
        prompt=caption_prompt(profile, description),
        tool=proposer_legende(tenant_id, profile, post_id),
    )
    return await social_content.editable_video_post(tenant_id, post_id)


async def draft_reply(tenant_id: UUID, received: str) -> str:
    """Propose the answer to a comment or message; `received` carries untrusted text."""
    profile = await social_content.get_profile(tenant_id)
    saved: list[str] = []
    await run_agent(
        tenant_id,
        agent=AGENT,
        trigger="social.reply",
        system=REPLY_PROMPT,
        prompt=reply_prompt(profile, received),
        tool=proposer_reponse(profile, saved),
        max_tokens=2000,
    )
    return saved[0]
