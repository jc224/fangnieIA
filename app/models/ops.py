from datetime import date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import BigInteger, ForeignKey, Numeric, UniqueConstraint, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, CreatedAtMixin, IdMixin, TenantMixin, one_of

EMPTY_OBJECT = text("'{}'::jsonb")
ZERO = text("0")


class ApprovalRequest(IdMixin, TenantMixin, Base):
    __tablename__ = "approval_request"
    __table_args__ = (
        one_of("status", "pending", "approved", "rejected", "expired", "executed", "failed"),
    )

    agent: Mapped[str]
    action_type: Mapped[str]
    target_label: Mapped[str]
    params: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=EMPTY_OBJECT)
    draft: Mapped[str]
    final: Mapped[str | None]
    status: Mapped[str] = mapped_column(server_default="pending")
    expires_at: Mapped[datetime] = mapped_column(
        server_default=func.now() + text("interval '24 hours'")
    )
    decided_by: Mapped[UUID | None] = mapped_column(ForeignKey("app_user.id"))
    decided_at: Mapped[datetime | None]
    executed_at: Mapped[datetime | None]
    error: Mapped[str | None]


class Event(CreatedAtMixin, TenantMixin, Base):
    """Append-only journal: the application role cannot update or delete rows."""

    __tablename__ = "event"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    type: Mapped[str]
    entity_type: Mapped[str]
    entity_id: Mapped[UUID | None]
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=EMPTY_OBJECT)


class AgentRun(IdMixin, TenantMixin, Base):
    __tablename__ = "agent_run"

    agent: Mapped[str]
    conversation_id: Mapped[UUID | None]
    trigger: Mapped[str]
    status: Mapped[str]
    tool_calls_count: Mapped[int] = mapped_column(server_default=ZERO)
    started_at: Mapped[datetime] = mapped_column(server_default=func.now())
    ended_at: Mapped[datetime | None]
    error: Mapped[str | None]


class ToolCall(IdMixin, TenantMixin, Base):
    __tablename__ = "tool_call"
    __table_args__ = (one_of("risk", "read", "write", "sensitive"),)

    agent_run_id: Mapped[UUID] = mapped_column(ForeignKey("agent_run.id"), index=True)
    name: Mapped[str]
    args: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=EMPTY_OBJECT)
    result: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    risk: Mapped[str]
    duration_ms: Mapped[int | None]
    error: Mapped[str | None]


class LlmCall(IdMixin, TenantMixin, Base):
    __tablename__ = "llm_call"

    agent_run_id: Mapped[UUID | None] = mapped_column(ForeignKey("agent_run.id"), index=True)
    purpose: Mapped[str]
    model: Mapped[str]
    input_tokens: Mapped[int] = mapped_column(server_default=ZERO)
    output_tokens: Mapped[int] = mapped_column(server_default=ZERO)
    cache_read_tokens: Mapped[int] = mapped_column(server_default=ZERO)
    cache_write_tokens: Mapped[int] = mapped_column(server_default=ZERO)
    cost_usd: Mapped[Decimal] = mapped_column(Numeric(10, 6), server_default=ZERO)
    latency_ms: Mapped[int | None]
    request_id: Mapped[str | None]


class UsageCost(IdMixin, TenantMixin, Base):
    __tablename__ = "usage_cost"
    __table_args__ = (UniqueConstraint("tenant_id", "day", "agent", "model"),)

    day: Mapped[date]
    agent: Mapped[str]
    model: Mapped[str]
    calls: Mapped[int] = mapped_column(server_default=ZERO)
    cost_usd: Mapped[Decimal] = mapped_column(Numeric(10, 6), server_default=ZERO)


class WebhookEvent(IdMixin, Base):
    __tablename__ = "webhook_event"
    __table_args__ = (one_of("source", "meta", "tiktok", "whatsapp", "djomy"),)

    source: Mapped[str]
    idempotency_key: Mapped[str] = mapped_column(unique=True)
    tenant_id: Mapped[UUID | None] = mapped_column(ForeignKey("tenant.id"), index=True)
    payload: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))
    received_at: Mapped[datetime] = mapped_column(server_default=func.now())
    processed_at: Mapped[datetime | None]
    error: Mapped[str | None]
