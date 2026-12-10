"""Tools of the social agent: the model proposes, the code checks and saves drafts."""

from datetime import UTC, date, datetime, time, timedelta
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.agents.base import Tool, ToolRejected
from app.core import social_content
from app.core.claims import amounts
from app.models import SocialPost
from app.schemas.social import BusinessProfile, DraftRequest

WEEK_SIZE = 8


class Publication(BaseModel):
    model_config = ConfigDict(extra="forbid")

    format: Literal["text", "photo", "video"]
    text: str = Field(min_length=1, max_length=2000)
    text_soussou: str = Field(min_length=1, max_length=2000)
    hashtags: list[str] = Field(min_length=1, max_length=8)
    call_to_action: str = Field(max_length=200)
    media_idea: str = Field(max_length=600)


class PlannedPublication(Publication):
    platform: Literal["facebook", "tiktok"]
    theme: str = Field(min_length=1, max_length=80)
    day: date
    hour: time


class Calendar(BaseModel):
    model_config = ConfigDict(extra="forbid")

    publications: list[PlannedPublication] = Field(min_length=WEEK_SIZE, max_length=WEEK_SIZE)


class Caption(BaseModel):
    model_config = ConfigDict(extra="forbid")

    caption: str = Field(min_length=1, max_length=1500)
    hashtags: list[str] = Field(min_length=1, max_length=8)


def _check_amounts(profile: BusinessProfile, *written: str) -> None:
    """Prices come from the business profile, never from the model."""
    invented = amounts(" ".join(written)) - amounts(" ".join(profile.model_dump().values()))
    if invented:
        raise ToolRejected(f"Montants absents du profil : {', '.join(sorted(invented))}")


def _written(publication: Publication) -> list[str]:
    return [
        publication.text,
        publication.text_soussou,
        publication.call_to_action,
        publication.media_idea,
    ]


def _draft(tenant_id: UUID, publication: Publication, **values: Any) -> SocialPost:
    fields = publication.model_dump(include=set(Publication.model_fields))
    return SocialPost(tenant_id=tenant_id, **fields, **values)


def proposer_calendrier(
    tenant_id: UUID, profile: BusinessProfile, start: date, saved: list[SocialPost]
) -> Tool:
    async def run(calendar: Calendar) -> dict[str, Any]:
        last = start + timedelta(days=6)
        posts = []
        for publication in calendar.publications:
            if not start <= publication.day <= last:
                raise ToolRejected(f"Les dates doivent aller du {start} au {last}.")
            _check_amounts(profile, *_written(publication))
            # Conakry is UTC.
            when = datetime.combine(publication.day, publication.hour.replace(tzinfo=None), UTC)
            values = {"platform": publication.platform, "theme": publication.theme}
            post = _draft(tenant_id, publication, scheduled_at=when, week_of=start, **values)
            posts.append(post)
        saved.extend(await social_content.save_week(tenant_id, start, posts))
        return {"saved": len(posts)}

    return Tool(
        name="proposer_calendrier",
        description="Enregistre en brouillon les 8 publications de la semaine.",
        args=Calendar,
        risk="write",
        run=run,
    )


def rediger_publication(
    tenant_id: UUID, profile: BusinessProfile, request: DraftRequest, saved: list[SocialPost]
) -> Tool:
    async def run(publication: Publication) -> dict[str, Any]:
        _check_amounts(profile, *_written(publication))
        post = _draft(
            tenant_id,
            publication,
            platform=request.platform,
            theme=request.theme,
            scheduled_at=request.scheduled_at,
        )
        saved.append(await social_content.save_post(tenant_id, post))
        return {"saved": 1}

    return Tool(
        name="rediger_publication",
        description="Enregistre en brouillon une publication rédigée.",
        args=Publication,
        risk="write",
        run=run,
    )


def proposer_legende(tenant_id: UUID, profile: BusinessProfile, post_id: UUID) -> Tool:
    async def run(proposal: Caption) -> dict[str, Any]:
        _check_amounts(profile, proposal.caption, *proposal.hashtags)
        await social_content.save_caption(tenant_id, post_id, proposal.caption, proposal.hashtags)
        return {"saved": 1}

    return Tool(
        name="proposer_legende",
        description="Enregistre la légende et les hashtags d'une vidéo TikTok.",
        args=Caption,
        risk="write",
        run=run,
    )
