from datetime import UTC, date, datetime
from typing import Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, Field, field_validator

from app.core.social import Platform
from app.core.statistics import PostReport
from app.models import SocialAccount, SocialInteraction, SocialPost


class SocialAccountOut(BaseModel):
    id: UUID
    platform: Platform
    name: str
    status: Literal["connected", "expired"]

    @classmethod
    def from_model(cls, account: SocialAccount) -> "SocialAccountOut":
        expires_at = account.token_expires_at
        expired = expires_at is not None and expires_at <= datetime.now(UTC)
        return cls.model_validate(
            {
                "id": account.id,
                "platform": account.platform,
                "name": account.name,
                "status": "expired" if expired else "connected",
            }
        )


class Authorization(BaseModel):
    authorization_url: str


class BusinessProfile(BaseModel):
    activity: str = Field("", max_length=1000)
    tone: str = Field("", max_length=200)
    objectives: str = Field("", max_length=1000)
    offer: str = Field("", max_length=1000)
    hours: str = Field("", max_length=200)
    forbidden_topics: str = Field("", max_length=1000)


class DraftRequest(BaseModel):
    platform: Platform
    theme: Literal["Promotion", "Astuce", "Nouveauté", "Coulisses"]
    tone: Literal["Chaleureux", "Professionnel", "Énergique"]
    scheduled_at: AwareDatetime
    # Long-form writing model, only on request.
    careful: bool = False

    @field_validator("scheduled_at")
    @classmethod
    def in_the_future(cls, value: datetime) -> datetime:
        if value <= datetime.now(UTC):
            raise ValueError("the publication date is in the past")
        return value


def media_url(media_id: UUID | str | None) -> str | None:
    return f"/api/v1/social/media/{media_id}" if media_id else None


class Submission(BaseModel):
    # Only needed when several pages are connected.
    account_id: UUID | None = None


class SocialPostOut(BaseModel):
    id: UUID
    platform: Platform
    status: Literal["draft", "pending_approval", "scheduled", "published", "failed", "rejected"]
    theme: str
    format: Literal["text", "photo", "video"]
    text: str
    text_soussou: str
    hashtags: list[str]
    call_to_action: str
    media_idea: str
    scheduled_at: datetime
    # The approved message, once validated.
    message: str | None
    media_url: str | None
    # Claims that the business profile does not justify.
    warnings: list[str]

    @classmethod
    def from_model(cls, post: SocialPost, warnings: list[str]) -> "SocialPostOut":
        computed = {"warnings": warnings, "media_url": media_url(post.media_id)}
        stored = set(cls.model_fields) - set(computed)
        values = {name: getattr(post, name) for name in stored}
        return cls.model_validate(values | computed)


class SocialInteractionOut(BaseModel):
    id: UUID
    kind: Literal["comment", "message"]
    author_name: str | None
    text: str
    received_at: datetime
    status: Literal["new", "draft_ready", "replied", "hidden", "escalated", "ignored"]
    intent: str | None
    urgency: Literal["normal", "high", "critical"]
    escalation_reason: str | None
    reply_draft: str | None
    # Claims of the proposed answer that the business profile does not justify.
    warnings: list[str]

    @classmethod
    def from_model(cls, item: SocialInteraction, warnings: list[str]) -> "SocialInteractionOut":
        stored = set(cls.model_fields) - {"warnings"}
        values = {name: getattr(item, name) for name in stored}
        return cls.model_validate(values | {"warnings": warnings})


class PostStatisticsOut(BaseModel):
    post_id: UUID
    text: str
    published_at: datetime
    captured_on: date
    # Null when Facebook does not give the value.
    reach: int | None
    views: int | None
    clicks: int | None
    interactions: int
    prospects: int

    @classmethod
    def from_report(cls, report: PostReport) -> "PostStatisticsOut":
        post, metric = report.post, report.metric
        return cls.model_validate(
            {
                "post_id": post.id,
                "text": post.message or post.text,
                "published_at": post.published_at,
                "captured_on": metric.captured_on,
                "reach": metric.reach,
                "views": metric.views,
                "clicks": metric.clicks,
                "interactions": report.interactions,
                "prospects": report.prospects,
            }
        )


class StatisticsOut(BaseModel):
    posts: list[PostStatisticsOut]
    # Identifiers of the best and weakest publications of the last 7 days.
    top: list[UUID]
    flop: list[UUID]
