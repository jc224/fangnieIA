from datetime import date, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import CheckConstraint, ForeignKey, LargeBinary, String, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, IdMixin, TenantMixin, one_of

# A publication can be changed or submitted only in these states.
EDITABLE_STATUSES = ("draft", "rejected", "failed")


class SocialAccount(IdMixin, TenantMixin, Base):
    """A page belongs to one tenant only, so that its webhooks have a single owner."""

    __tablename__ = "social_account"
    __table_args__ = (
        UniqueConstraint("platform", "external_id"),
        one_of("platform", "facebook", "tiktok"),
    )

    platform: Mapped[str]
    external_id: Mapped[str]
    name: Mapped[str]
    access_token_enc: Mapped[bytes] = mapped_column(LargeBinary)
    refresh_token_enc: Mapped[bytes | None] = mapped_column(LargeBinary)
    token_expires_at: Mapped[datetime | None]
    scopes: Mapped[list[str]] = mapped_column(ARRAY(String), server_default=text("'{}'"))


class MediaAsset(IdMixin, TenantMixin, Base):
    __tablename__ = "media_asset"

    storage_path: Mapped[str]
    mime: Mapped[str]
    size_bytes: Mapped[int]
    # Videos only.
    duration_s: Mapped[int | None]


class SocialPost(IdMixin, TenantMixin, Base):
    """A publication of the editorial calendar; nothing is sent before validation."""

    __tablename__ = "social_post"
    __table_args__ = (
        one_of("platform", "facebook", "tiktok"),
        one_of(
            "status", "draft", "pending_approval", "scheduled", "published", "failed", "rejected"
        ),
        one_of("format", "text", "photo", "video"),
    )

    platform: Mapped[str]
    status: Mapped[str] = mapped_column(server_default="draft")
    theme: Mapped[str]
    format: Mapped[str]
    text: Mapped[str]
    text_soussou: Mapped[str]
    hashtags: Mapped[list[str]] = mapped_column(ARRAY(String))
    call_to_action: Mapped[str]
    media_idea: Mapped[str]
    scheduled_at: Mapped[datetime]
    week_of: Mapped[date | None]
    account_id: Mapped[UUID | None] = mapped_column(ForeignKey("social_account.id"))
    media_id: Mapped[UUID | None] = mapped_column(ForeignKey("media_asset.id"))
    # The approved message, written only by the executor of the validation.
    message: Mapped[str | None]
    # Choices validated for a TikTok publication, written by the executor.
    tiktok_options: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    attempted_at: Mapped[datetime | None]
    published_at: Mapped[datetime | None]
    external_post_id: Mapped[str | None]
    # Identifier of the page story, which comments and statistics refer to.
    story_id: Mapped[str | None]
    error: Mapped[str | None]


class SocialInteraction(IdMixin, TenantMixin, Base):
    """A comment, Messenger or WhatsApp message received. Its content is untrusted."""

    __tablename__ = "social_interaction"
    __table_args__ = (
        UniqueConstraint("tenant_id", "external_id"),
        one_of("kind", "comment", "message", "whatsapp"),
        CheckConstraint("(kind = 'whatsapp') = (account_id IS NULL)", name="account"),
        one_of("urgency", "normal", "high", "critical"),
        one_of("status", "new", "draft_ready", "replied", "hidden", "escalated", "ignored"),
    )

    # The page that received it; WhatsApp is not tied to a page.
    account_id: Mapped[UUID | None] = mapped_column(ForeignKey("social_account.id"))
    kind: Mapped[str]
    external_id: Mapped[str]
    author_external_id: Mapped[str]
    author_name: Mapped[str | None]
    # Story of the commented publication.
    post_external_id: Mapped[str | None]
    text: Mapped[str]
    received_at: Mapped[datetime]
    status: Mapped[str] = mapped_column(server_default="new")
    intent: Mapped[str | None]
    urgency: Mapped[str] = mapped_column(server_default="normal")
    confidence: Mapped[float | None]
    # Why a human has to take over.
    escalation_reason: Mapped[str | None]
    reply_draft: Mapped[str | None]
    # Marks the only attempt to answer or hide.
    attempted_at: Mapped[datetime | None]


class PostMetric(IdMixin, TenantMixin, Base):
    """The statistics of a publication on one day; a value the network withholds is null."""

    __tablename__ = "post_metric"
    __table_args__ = (UniqueConstraint("post_id", "captured_on"),)

    post_id: Mapped[UUID] = mapped_column(ForeignKey("social_post.id", ondelete="CASCADE"))
    captured_on: Mapped[date]
    reach: Mapped[int | None]
    views: Mapped[int | None]
    reactions: Mapped[int]
    comments: Mapped[int]
    shares: Mapped[int]
    clicks: Mapped[int | None]
