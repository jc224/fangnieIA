from datetime import datetime
from uuid import UUID

from sqlalchemy import BigInteger, ForeignKey, Index, UniqueConstraint, func, text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, IdMixin, TenantMixin, one_of


class Contact(IdMixin, TenantMixin, Base):
    """A person who wrote to a page first; nothing is collected from their profile."""

    __tablename__ = "contact"
    __table_args__ = (
        UniqueConstraint("tenant_id", "external_id"),
        UniqueConstraint("tenant_id", "messenger_id"),
        one_of("source", "facebook", "messenger", "whatsapp"),
    )

    name: Mapped[str | None]
    source: Mapped[str]
    # Identifier the person was first seen with; a phone number on WhatsApp.
    external_id: Mapped[str]
    # Messenger identifier of a person first seen in a comment.
    messenger_id: Mapped[str | None]


class Lead(IdMixin, TenantMixin, Base):
    __tablename__ = "lead"
    __table_args__ = (
        one_of(
            "stage", "new", "contacted", "qualified", "quote_sent", "negotiation", "won", "lost"
        ),
        one_of("timeline", "now", "soon", "later"),
    )

    contact_id: Mapped[UUID] = mapped_column(
        ForeignKey("contact.id", ondelete="CASCADE"), index=True
    )
    stage: Mapped[str] = mapped_column(server_default="new")
    source_interaction_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("social_interaction.id", ondelete="SET NULL")
    )
    last_activity_at: Mapped[datetime] = mapped_column(server_default=func.now())
    # Qualification, only filled with what the person said.
    need: Mapped[str | None]
    budget_gnf: Mapped[int | None] = mapped_column(BigInteger)
    timeline: Mapped[str | None]
    decision_maker: Mapped[bool | None]


class FollowUp(IdMixin, TenantMixin, Base):
    """A reminder to a silent prospect; sent only once its request is approved."""

    __tablename__ = "follow_up"
    __table_args__ = (
        one_of("step", "d1", "d3", "d7"),
        one_of("status", "planned", "pending_approval", "sent", "cancelled", "failed"),
        Index(
            "uq_follow_up_open",
            "lead_id",
            "step",
            unique=True,
            postgresql_where=text("status IN ('planned', 'pending_approval')"),
        ),
    )

    lead_id: Mapped[UUID] = mapped_column(ForeignKey("lead.id", ondelete="CASCADE"), index=True)
    # The answered message, which gives the channel and the 24 h window.
    interaction_id: Mapped[UUID] = mapped_column(
        ForeignKey("social_interaction.id", ondelete="CASCADE")
    )
    step: Mapped[str]
    due_at: Mapped[datetime]
    status: Mapped[str] = mapped_column(server_default="planned")
    approval_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("approval_request.id", ondelete="SET NULL")
    )


class Task(IdMixin, TenantMixin, Base):
    """Something the manager has to do, noted by hand or by the assistant."""

    __tablename__ = "task"
    __table_args__ = (one_of("created_by", "agent", "user"),)

    title: Mapped[str]
    due_at: Mapped[datetime | None]
    done_at: Mapped[datetime | None]
    reminded_at: Mapped[datetime | None]
    created_by: Mapped[str]
