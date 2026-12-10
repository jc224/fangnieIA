from datetime import date, datetime
from uuid import UUID

from sqlalchemy import ForeignKey, LargeBinary, String, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import ARRAY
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
    attempted_at: Mapped[datetime | None]
    published_at: Mapped[datetime | None]
    external_post_id: Mapped[str | None]
    error: Mapped[str | None]
