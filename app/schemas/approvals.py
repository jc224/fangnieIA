from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, StringConstraints

from app.models import ApprovalRequest
from app.schemas.social import media_url

MessageText = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)
]


class ApprovalEdit(BaseModel):
    text: MessageText


class ApprovalDecision(BaseModel):
    text: MessageText | None = None


def current_text(request: ApprovalRequest) -> str:
    return request.final if request.final is not None else request.draft


class Approval(BaseModel):
    id: UUID
    agent: str
    action_type: str
    target_label: str
    text: str
    status: Literal["pending", "approved", "rejected", "expired", "executed", "failed"]
    created_at: datetime
    expires_at: datetime
    media_url: str | None
    # Claims of a publication that the business profile does not justify.
    warnings: list[str]

    @classmethod
    def from_model(cls, request: ApprovalRequest, warnings: list[str]) -> "Approval":
        computed = {
            "text": current_text(request),
            "warnings": warnings,
            "media_url": media_url(request.params.get("media_id")),
        }
        stored = set(cls.model_fields) - set(computed)
        values = {name: getattr(request, name) for name in stored}
        return cls.model_validate(values | computed)
