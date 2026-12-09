from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, StringConstraints

from app.models import ApprovalRequest

MessageText = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)
]


class ApprovalEdit(BaseModel):
    text: MessageText


class ApprovalDecision(BaseModel):
    text: MessageText | None = None


class Approval(BaseModel):
    id: UUID
    agent: str
    action_type: str
    target_label: str
    text: str
    status: Literal["pending", "approved", "rejected", "expired", "executed", "failed"]
    created_at: datetime
    expires_at: datetime

    @classmethod
    def from_model(cls, request: ApprovalRequest) -> "Approval":
        values = {name: getattr(request, name) for name in cls.model_fields if name != "text"}
        values["text"] = request.final if request.final is not None else request.draft
        return cls.model_validate(values)
