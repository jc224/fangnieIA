from typing import Literal
from uuid import UUID

from fastapi import APIRouter

from app.core import approvals
from app.deps import Authenticated
from app.schemas.approvals import Approval, ApprovalDecision, ApprovalEdit

router = APIRouter(prefix="/approvals")


@router.get("")
async def list_approvals(
    user: Authenticated, view: Literal["pending", "history"] = "pending"
) -> list[Approval]:
    requests = await approvals.list_requests(user.identity.tenant_id, pending=view == "pending")
    return [Approval.from_model(request) for request in requests]


@router.get("/{approval_id}")
async def read_approval(
    approval_id: UUID, user: Authenticated, signature: str | None = None
) -> Approval:
    tenant_id = user.identity.tenant_id
    if signature is not None:
        approvals.check_signature(tenant_id, approval_id, signature)
    return Approval.from_model(await approvals.get_request(tenant_id, approval_id))


@router.patch("/{approval_id}")
async def edit_approval(approval_id: UUID, body: ApprovalEdit, user: Authenticated) -> Approval:
    request = await approvals.edit(user.identity.tenant_id, approval_id, body.text)
    return Approval.from_model(request)


@router.post("/{approval_id}/approve")
async def approve_approval(
    approval_id: UUID, body: ApprovalDecision, user: Authenticated
) -> Approval:
    identity = user.identity
    request = await approvals.approve(identity.tenant_id, approval_id, identity.user_id, body.text)
    return Approval.from_model(request)


@router.post("/{approval_id}/reject")
async def reject_approval(approval_id: UUID, user: Authenticated) -> Approval:
    identity = user.identity
    request = await approvals.reject(identity.tenant_id, approval_id, identity.user_id)
    return Approval.from_model(request)
