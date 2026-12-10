from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.core.scoring import FactorKey, Score, Temperature
from app.models import Contact, FollowUp, Lead

Source = Literal["facebook", "messenger", "whatsapp"]
Stage = Literal["new", "contacted", "qualified", "quote_sent", "negotiation", "won", "lost"]
# Under a month, one to three months, later.
Timeline = Literal["now", "soon", "later"]


class Qualification(BaseModel):
    """What the person said about their project; null for what is still unknown."""

    model_config = ConfigDict(extra="forbid")

    need: str | None = Field(min_length=1, max_length=500)
    budget_gnf: int | None = Field(ge=1, le=10**15)
    timeline: Timeline | None
    decision_maker: bool | None


class ScoreFactor(BaseModel):
    key: FactorKey
    points: float


class FollowUpOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    step: Literal["d1", "d3", "d7"]
    due_at: datetime
    status: Literal["planned", "pending_approval", "sent", "cancelled", "failed"]


class LeadOut(BaseModel):
    id: UUID
    name: str | None
    source: Source
    stage: Stage
    # What the person wrote first; null once erased.
    message: str | None
    last_activity_at: datetime
    need: str | None
    budget_gnf: int | None
    timeline: Timeline | None
    decision_maker: bool | None
    score: int
    temperature: Temperature
    factors: list[ScoreFactor]
    follow_ups: list[FollowUpOut]

    @classmethod
    def from_model(
        cls,
        lead: Lead,
        contact: Contact,
        message: str | None,
        score: Score,
        follow_ups: list[FollowUp],
    ) -> "LeadOut":
        values = {name: getattr(lead, name) for name in Qualification.model_fields}
        return cls.model_validate(
            values
            | {
                "id": lead.id,
                "name": contact.name,
                "source": contact.source,
                "stage": lead.stage,
                "message": message or None,
                "last_activity_at": lead.last_activity_at,
                "score": score.value,
                "temperature": score.temperature,
                "factors": [{"key": k, "points": v} for k, v in score.factors.items()],
                "follow_ups": [FollowUpOut.model_validate(one) for one in follow_ups],
            }
        )
