from typing import Literal
from uuid import UUID

from fastapi import APIRouter

from app.core import approvals, followup_sending, inbound, replies, social_content
from app.core.claims import find_claims
from app.deps import Authenticated
from app.models import ApprovalRequest
from app.schemas.approvals import Approval, ApprovalDecision, ApprovalEdit, current_text

router = APIRouter(prefix="/approvals")


def _is_checked(request: ApprovalRequest) -> bool:
    """Texts that will be sent are compared with the business profile."""
    sent = (replies.REPLY_COMMENT, replies.REPLY_MESSAGE, followup_sending.SEND_FOLLOW_UP)
    return request.action_type.startswith("publish_") or request.action_type in sent


async def _present(tenant_id: UUID, *requests: ApprovalRequest) -> list[Approval]:
    profile = await social_content.get_profile(tenant_id)
    answered = {
        r.id: UUID(r.params["interaction_id"]) for r in requests if "interaction_id" in r.params
    }
    contexts = await inbound.contexts(tenant_id, list(answered.values()))
    presented = []
    for request in requests:
        claims = find_claims(profile, current_text(request)) if _is_checked(request) else []
        context = contexts.get(answered[request.id]) if request.id in answered else None
        presented.append(Approval.from_model(request, claims, context))
    return presented


@router.get("")
async def list_approvals(
    user: Authenticated, view: Literal["pending", "history"] = "pending"
) -> list[Approval]:
    requests = await approvals.list_requests(user.identity.tenant_id, pending=view == "pending")
    return await _present(user.identity.tenant_id, *requests)


@router.get("/{approval_id}")
async def read_approval(
    approval_id: UUID, user: Authenticated, signature: str | None = None
) -> Approval:
    tenant_id = user.identity.tenant_id
    if signature is not None:
        approvals.check_signature(tenant_id, approval_id, signature)
    [approval] = await _present(tenant_id, await approvals.get_request(tenant_id, approval_id))
    return approval


@router.patch("/{approval_id}")
async def edit_approval(approval_id: UUID, body: ApprovalEdit, user: Authenticated) -> Approval:
    request = await approvals.edit(user.identity.tenant_id, approval_id, body.text)
    [approval] = await _present(user.identity.tenant_id, request)
    return approval


@router.post("/{approval_id}/approve")
async def approve_approval(
    approval_id: UUID, body: ApprovalDecision, user: Authenticated
) -> Approval:
    identity = user.identity
    request = await approvals.approve(identity.tenant_id, approval_id, identity.user_id, body.text)
    [approval] = await _present(identity.tenant_id, request)
    return approval


@router.post("/{approval_id}/reject")
async def reject_approval(approval_id: UUID, user: Authenticated) -> Approval:
    identity = user.identity
    request = await approvals.reject(identity.tenant_id, approval_id, identity.user_id)
    [approval] = await _present(identity.tenant_id, request)
    return approval
