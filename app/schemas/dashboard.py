from datetime import UTC, datetime
from enum import IntEnum
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints

MoveAction = Literal["next", "lose", "reopen"]
ActivityType = Literal[
    "message.received",
    "lead.created",
    "lead.qualified",
    "lead.stage_changed",
    "follow_up.planned",
    "quote.created",
    "payment.paid",
    "approval.requested",
    "approval.executed",
    "approval.failed",
    "social_post.drafted",
    "task.created",
    "task.done",
    "agent.handed_off",
]
ChatAgent = Literal[
    "orchestrator",
    "sales",
    "social",
    "tracking",
    "appointments",
    "specs",
    "support",
]
TaskTitle = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
# Conakry is UTC: a time given without an offset is read as such.
DueAt = Annotated[
    datetime, AfterValidator(lambda value: value if value.tzinfo else value.replace(tzinfo=UTC))
]


class Period(IntEnum):
    WEEK = 7
    MONTH = 30
    QUARTER = 90


class IntentCount(BaseModel):
    intent: str
    count: int
    percent: int


class Kpis(BaseModel):
    conversations: int
    prospects: int
    conversion_percent: int | None
    revenue_gnf: int
    intents: list[IntentCount]


class ActivityOut(BaseModel):
    id: int
    type: ActivityType
    created_at: datetime
    # Only for the entries about a validation request.
    agent: str | None
    action_type: str | None
    target_label: str | None


class LeadMove(BaseModel):
    action: MoveAction


class TaskIn(BaseModel):
    title: TaskTitle
    due_at: DueAt | None = None


class TaskOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    title: str
    due_at: datetime | None
    done_at: datetime | None
    created_by: Literal["agent", "user"]


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    text: str = Field(min_length=1, max_length=2000)


class ChatRequest(BaseModel):
    # The conversation is kept by the screen only; its last message is the new one.
    messages: list[ChatMessage] = Field(min_length=1, max_length=10)


class ChatReply(BaseModel):
    model_config = ConfigDict(extra="forbid")

    agent: ChatAgent
    urgent: bool
    text: str = Field(min_length=1, max_length=2000)
