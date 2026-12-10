"""Human validation: nothing sensitive runs until its request is approved."""

import logging
import time
from collections.abc import Awaitable, Callable, Sequence
from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.core import events, security
from app.core.errors import (
    ApprovalNotFound,
    ApprovalNotPending,
    Forbidden,
    TemplateNotEditable,
)
from app.core.queue import enqueue
from app.db import global_session, tenant_session
from app.models import ApprovalRequest, Tenant

HISTORY_LIMIT = 50
LINK_TTL_SECONDS = 24 * 3600

logger = logging.getLogger(__name__)

Executor = Callable[[UUID, dict[str, Any], str], Awaitable[None]]
Closer = Callable[[AsyncSession, dict[str, Any], str], Awaitable[None]]
_executors: dict[str, Executor] = {}
_closers: dict[str, Closer] = {}


def register(action_type: str) -> Callable[[Executor], Executor]:
    def add(executor: Executor) -> Executor:
        _executors[action_type] = executor
        return executor

    return add


def register_closer(action_type: str) -> Callable[[Closer], Closer]:
    """Called, in the same transaction, when a request is rejected or expires."""

    def add(closer: Closer) -> Closer:
        _closers[action_type] = closer
        return closer

    return add


async def _close(db: AsyncSession, request: ApprovalRequest, status: str) -> None:
    closer = _closers.get(request.action_type)
    if closer is not None and request.params:
        await closer(db, request.params, status)


async def _simulate(tenant_id: UUID, params: dict[str, Any], text: str) -> None:
    logger.info("fake execution for tenant %s: %s", tenant_id, text)


def _executor_for(action_type: str) -> Executor:
    """Outside fake mode, an action without a real executor fails instead of being simulated."""
    if action_type in _executors:
        return _executors[action_type]
    settings = get_settings()
    if settings.connectors_mode == "fake" and settings.app_env != "prod":
        return _simulate
    raise LookupError(f"no executor for action {action_type}")


def _signature(tenant_id: UUID, approval_id: UUID, expires: str) -> str:
    return security.sign(f"approval:{tenant_id}:{approval_id}:{expires}")


def signed_link(tenant_id: UUID, approval_id: UUID) -> str:
    """The link only points to the request: opening it still requires a session."""
    expires = str(int(time.time()) + LINK_TTL_SECONDS)
    signature = f"{expires}.{_signature(tenant_id, approval_id, expires)}"
    return f"{get_settings().app_base_url}/validations?demande={approval_id}&signature={signature}"


def check_signature(tenant_id: UUID, approval_id: UUID, value: str) -> None:
    expires, _, signature = value.partition(".")
    valid = security.matches(signature, _signature(tenant_id, approval_id, expires))
    if not valid or int(expires) < time.time():
        raise Forbidden


async def add_request(
    db: AsyncSession,
    tenant_id: UUID,
    *,
    agent: str,
    action_type: str,
    target_label: str,
    draft: str,
    params: dict[str, Any] | None = None,
    expires_at: datetime | None = None,
) -> UUID:
    """Add the request to the caller's transaction; the caller then queues the notification."""
    request = ApprovalRequest(
        tenant_id=tenant_id,
        agent=agent,
        action_type=action_type,
        target_label=target_label,
        draft=draft,
        params=params or {},
    )
    if expires_at is not None:
        request.expires_at = expires_at
    db.add(request)
    await db.flush()
    events.record(db, tenant_id, "approval.requested", "approval_request", request.id)
    return request.id


async def request_approval(
    tenant_id: UUID,
    *,
    agent: str,
    action_type: str,
    target_label: str,
    draft: str,
    params: dict[str, Any] | None = None,
) -> UUID:
    """What a sensitive tool calls instead of acting."""
    async with tenant_session(tenant_id) as db:
        approval_id = await add_request(
            db,
            tenant_id,
            agent=agent,
            action_type=action_type,
            target_label=target_label,
            draft=draft,
            params=params,
        )
    await enqueue("notify_approval_task", tenant_id, approval_id)
    return approval_id


async def list_requests(tenant_id: UUID, *, pending: bool) -> Sequence[ApprovalRequest]:
    query = select(ApprovalRequest).order_by(ApprovalRequest.created_at.desc())
    if pending:
        query = query.where(
            ApprovalRequest.status == "pending", ApprovalRequest.expires_at > func.now()
        )
    else:
        query = query.where(ApprovalRequest.status != "pending").limit(HISTORY_LIMIT)
    async with tenant_session(tenant_id) as db:
        return (await db.scalars(query)).all()


async def _find(db: AsyncSession, approval_id: UUID) -> ApprovalRequest:
    request = await db.get(ApprovalRequest, approval_id)
    if request is None:
        raise ApprovalNotFound
    return request


async def get_request(tenant_id: UUID, approval_id: UUID) -> ApprovalRequest:
    async with tenant_session(tenant_id) as db:
        return await _find(db, approval_id)


async def _change_pending(
    db: AsyncSession, approval_id: UUID, values: dict[str, Any]
) -> ApprovalRequest:
    """Atomic, so that two decisions on the same request cannot both succeed."""
    changed: ApprovalRequest | None = await db.scalar(
        update(ApprovalRequest)
        .where(
            ApprovalRequest.id == approval_id,
            ApprovalRequest.status == "pending",
            ApprovalRequest.expires_at > func.now(),
        )
        .values(**values)
        .returning(ApprovalRequest)
    )
    if changed is None:
        await _find(db, approval_id)
        raise ApprovalNotPending
    return changed


def _check_editable(request: ApprovalRequest, text: str) -> None:
    """Raised inside the transaction of the change, which is then rolled back."""
    if "template" in request.params and text != request.draft:
        raise TemplateNotEditable


async def edit(tenant_id: UUID, approval_id: UUID, text: str) -> ApprovalRequest:
    async with tenant_session(tenant_id) as db:
        request = await _change_pending(db, approval_id, {"final": text})
        _check_editable(request, text)
        events.record(db, tenant_id, "approval.edited", "approval_request", approval_id)
    return request


async def _decide(
    tenant_id: UUID, approval_id: UUID, user_id: UUID, status: str, text: str | None = None
) -> ApprovalRequest:
    values: dict[str, Any] = {"status": status, "decided_by": user_id, "decided_at": func.now()}
    if text is not None:
        values["final"] = text
    async with tenant_session(tenant_id) as db:
        request = await _change_pending(db, approval_id, values)
        if text is not None:
            _check_editable(request, text)
        if status == "rejected":
            await _close(db, request, status)
        events.record(
            db,
            tenant_id,
            "approval.decided",
            "approval_request",
            approval_id,
            {"decision": status, "user_id": str(user_id)},
        )
    return request


async def approve(
    tenant_id: UUID, approval_id: UUID, user_id: UUID, text: str | None = None
) -> ApprovalRequest:
    request = await _decide(tenant_id, approval_id, user_id, "approved", text)
    await enqueue("execute_approval_task", tenant_id, approval_id)
    return request


async def reject(tenant_id: UUID, approval_id: UUID, user_id: UUID) -> ApprovalRequest:
    return await _decide(tenant_id, approval_id, user_id, "rejected")


async def _claim(tenant_id: UUID, approval_id: UUID) -> ApprovalRequest | None:
    """executed_at marks the attempt: an action is never run twice, even after a crash."""
    async with tenant_session(tenant_id) as db:
        claimed: ApprovalRequest | None = await db.scalar(
            update(ApprovalRequest)
            .where(
                ApprovalRequest.id == approval_id,
                ApprovalRequest.status == "approved",
                ApprovalRequest.executed_at.is_(None),
            )
            .values(executed_at=func.now())
            .returning(ApprovalRequest)
        )
    return claimed


async def execute_approved(tenant_id: UUID, approval_id: UUID) -> None:
    request = await _claim(tenant_id, approval_id)
    if request is None:
        return
    status, error = "executed", None
    try:
        executor = _executor_for(request.action_type)
        text = request.final if request.final is not None else request.draft
        await executor(tenant_id, request.params, text)
    except Exception as failure:
        logger.exception("approval %s failed", approval_id)
        status, error = "failed", type(failure).__name__
    async with tenant_session(tenant_id) as db:
        await db.execute(
            update(ApprovalRequest)
            .where(ApprovalRequest.id == approval_id)
            .values(status=status, error=error)
        )
        events.record(db, tenant_id, f"approval.{status}", "approval_request", approval_id)


async def _sweep_tenant(tenant_id: UUID) -> None:
    async with tenant_session(tenant_id) as db:
        expired = await db.scalars(
            update(ApprovalRequest)
            .where(ApprovalRequest.status == "pending", ApprovalRequest.expires_at <= func.now())
            .values(status="expired")
            .returning(ApprovalRequest)
        )
        for request in expired.all():
            await _close(db, request, "expired")
            events.record(db, tenant_id, "approval.expired", "approval_request", request.id)
        # Approved but never attempted: the job was lost, so it is queued again.
        stuck = await db.scalars(
            select(ApprovalRequest.id).where(
                ApprovalRequest.status == "approved", ApprovalRequest.executed_at.is_(None)
            )
        )
        stuck_ids = stuck.all()
    for approval_id in stuck_ids:
        await enqueue("execute_approval_task", tenant_id, approval_id)


async def sweep() -> None:
    """Hourly: expire old requests, one tenant at a time under RLS."""
    async with global_session() as db:
        tenant_ids = (await db.scalars(select(Tenant.id))).all()
    for tenant_id in tenant_ids:
        await _sweep_tenant(tenant_id)
