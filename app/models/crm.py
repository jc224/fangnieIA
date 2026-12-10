from datetime import datetime
from uuid import UUID

from sqlalchemy import ForeignKey, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, IdMixin, TenantMixin, one_of


class Contact(IdMixin, TenantMixin, Base):
    """A person who wrote to a page first; nothing is collected from their profile."""

    __tablename__ = "contact"
    __table_args__ = (
        UniqueConstraint("tenant_id", "external_id"),
        one_of("source", "facebook", "messenger"),
    )

    name: Mapped[str | None]
    source: Mapped[str]
    external_id: Mapped[str]


class Lead(IdMixin, TenantMixin, Base):
    __tablename__ = "lead"
    __table_args__ = (
        one_of(
            "stage", "new", "contacted", "qualified", "quote_sent", "negotiation", "won", "lost"
        ),
    )

    contact_id: Mapped[UUID] = mapped_column(
        ForeignKey("contact.id", ondelete="CASCADE"), index=True
    )
    stage: Mapped[str] = mapped_column(server_default="new")
    source_interaction_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("social_interaction.id", ondelete="SET NULL")
    )
    last_activity_at: Mapped[datetime] = mapped_column(server_default=func.now())
