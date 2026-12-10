from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import ForeignKey, Numeric, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, IdMixin, TenantMixin, one_of


class Tenant(IdMixin, Base):
    __tablename__ = "tenant"
    __table_args__ = (
        one_of("plan", "discovery", "essential", "pro", "business"),
        one_of("status", "active", "suspended"),
    )

    name: Mapped[str]
    slug: Mapped[str] = mapped_column(unique=True)
    plan: Mapped[str] = mapped_column(server_default="discovery")
    llm_budget_usd: Mapped[Decimal] = mapped_column(Numeric(8, 2), server_default=text("5"))
    timezone: Mapped[str] = mapped_column(server_default="Africa/Conakry")
    business_profile: Mapped[dict[str, Any]] = mapped_column(
        JSONB, server_default=text("'{}'::jsonb")
    )
    quote_settings: Mapped[dict[str, Any]] = mapped_column(
        JSONB, server_default=text("'{}'::jsonb")
    )
    status: Mapped[str] = mapped_column(server_default="active")


class AppUser(IdMixin, Base):
    __tablename__ = "app_user"

    name: Mapped[str]
    phone: Mapped[str] = mapped_column(unique=True)
    email: Mapped[str | None]
    is_superadmin: Mapped[bool] = mapped_column(server_default=text("false"))


class Membership(IdMixin, TenantMixin, Base):
    __tablename__ = "membership"
    __table_args__ = (
        UniqueConstraint("tenant_id", "user_id"),
        one_of("role", "owner", "member"),
    )

    user_id: Mapped[UUID] = mapped_column(ForeignKey("app_user.id"), index=True)
    role: Mapped[str]


class LoginCode(IdMixin, Base):
    __tablename__ = "login_code"

    user_id: Mapped[UUID] = mapped_column(ForeignKey("app_user.id"), index=True)
    code_hash: Mapped[str]
    expires_at: Mapped[datetime]
    used_at: Mapped[datetime | None]
    attempts: Mapped[int] = mapped_column(server_default=text("0"))
