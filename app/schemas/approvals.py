from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, StringConstraints

from app.models import ApprovalRequest
from app.schemas.sales import quote_url
from app.schemas.social import TikTokOptions, media_url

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
    # The PDF to read before validating its sending.
    quote_url: str | None
    # False for an approved message template, sent as it is.
    editable: bool
    # Choices of a TikTok publication, shown before validating.
    tiktok_options: TikTokOptions | None
    # Claims of a publication or answer that the business profile does not justify.
    warnings: list[str]
    # What the person wrote, when the request answers a comment or a message.
    context: str | None

    @classmethod
    def from_model(
        cls, request: ApprovalRequest, warnings: list[str], context: str | None
    ) -> "Approval":
        computed = {
            "context": context,
            "text": current_text(request),
            "warnings": warnings,
            "editable": "template" not in request.params,
            "media_url": media_url(request.params.get("media_id")),
            "quote_url": quote_url(request.params.get("quote_id")),
            "tiktok_options": request.params.get("options"),
        }
        stored = set(cls.model_fields) - set(computed)
        values = {name: getattr(request, name) for name in stored}
        return cls.model_validate(values | computed)
