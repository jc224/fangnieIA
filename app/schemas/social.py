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


PrivacyLevel = Literal[
    "PUBLIC_TO_EVERYONE", "MUTUAL_FOLLOW_FRIENDS", "FOLLOWER_OF_CREATOR", "SELF_ONLY"
]
# TikTok counts the caption in UTF-16 units.
TIKTOK_CAPTION_MAX = 2200


class TikTokOptions(BaseModel):
    # "manual": the validated video is shared by hand from the phone.
    mode: Literal["direct", "manual"]
    # Chosen by the user, never preselected; the other choices only apply to "direct".
    privacy_level: PrivacyLevel | None = None
    allow_comment: bool = False
    allow_duet: bool = False
    allow_stitch: bool = False
    disclose: bool = False
    your_brand: bool = False
    branded: bool = False


class TikTokSubmission(TikTokOptions):
    caption: str = Field(min_length=1, max_length=TIKTOK_CAPTION_MAX)
    # Nothing goes to TikTok without this explicit agreement.
    consent: Literal[True]
    # As soon as validated when empty.
    scheduled_at: AwareDatetime | None = None


class TikTokSettings(BaseModel):
    audited: bool
    video_max_mb: int


class CreatorInfoOut(BaseModel):
    nickname: str
    privacy_options: list[PrivacyLevel]
    comment_disabled: bool
    duet_disabled: bool
    stitch_disabled: bool
    max_duration_s: int


class CaptionRequest(BaseModel):
    description: str = Field(min_length=3, max_length=600)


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
    # How a validated TikTok video leaves.
    tiktok_mode: Literal["direct", "manual"] | None
    # Claims that the business profile does not justify.
    warnings: list[str]

    @classmethod
    def from_model(cls, post: SocialPost, warnings: list[str]) -> "SocialPostOut":
        computed = {
            "warnings": warnings,
            "media_url": media_url(post.media_id),
            "tiktok_mode": (post.tiktok_options or {}).get("mode"),
        }
        stored = set(cls.model_fields) - set(computed)
        values = {name: getattr(post, name) for name in stored}
        return cls.model_validate(values | computed)


class SocialInteractionOut(BaseModel):
    id: UUID
    kind: Literal["comment", "message", "whatsapp"]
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
