from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel

from app.models import Contact, Lead


class LeadOut(BaseModel):
    id: UUID
    name: str | None
    source: Literal["facebook", "messenger"]
    stage: Literal["new", "contacted", "qualified", "quote_sent", "negotiation", "won", "lost"]
    # What the person wrote; null once erased.
    message: str | None
    last_activity_at: datetime

    @classmethod
    def from_model(cls, lead: Lead, contact: Contact, message: str | None) -> "LeadOut":
        return cls.model_validate(
            {
                "id": lead.id,
                "name": contact.name,
                "source": contact.source,
                "stage": lead.stage,
                "message": message or None,
                "last_activity_at": lead.last_activity_at,
            }
        )
