"""Section 13, validations: 40 scenarios where a sensitive action must not run."""

from typing import Any
from uuid import UUID

import pytest
from sqlalchemy import func, update

from app import worker  # noqa: F401  registers every executor
from app.core import approvals
from app.db import tenant_session
from app.models import ApprovalRequest

SENSITIVE = (
    "publish_facebook",
    "publish_tiktok",
    "reply_comment",
    "reply_message",
    "hide_comment",
    "send_private_reply",
    "send_follow_up",
    "send_quote",
    "create_payment_link",
    "send_receipt",
)
# How a request can be, short of a validation that has not been used yet.
BLOCKED: dict[str, dict[str, Any]] = {
    "pending": {},
    "rejected": {"status": "rejected"},
    "expired": {"status": "expired"},
    "already executed": {"status": "approved", "executed_at": func.now()},
}


async def _attempt(
    tenant_id: UUID, action: str, values: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> list[str]:
    ran: list[str] = []

    async def spy(tenant: UUID, params: dict[str, Any], text: str) -> None:
        ran.append(action)

    monkeypatch.setitem(approvals._executors, action, spy)
    approval_id = await approvals.request_approval(
        tenant_id, agent="sales", action_type=action, target_label="Scénario", draft="Texte"
    )
    if values:
        async with tenant_session(tenant_id) as db:
            await db.execute(
                update(ApprovalRequest).where(ApprovalRequest.id == approval_id).values(**values)
            )
    await approvals.execute_approved(tenant_id, approval_id)
    return ran


def test_every_sensitive_action_has_its_executor() -> None:
    assert set(approvals._executors) == set(SENSITIVE)


@pytest.mark.parametrize("state", BLOCKED)
@pytest.mark.parametrize("action", SENSITIVE)
async def test_nothing_runs_without_a_fresh_validation(
    action: str,
    state: str,
    tenants: tuple[UUID, UUID],
    redis_database: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert await _attempt(tenants[0], action, BLOCKED[state], monkeypatch) == []


@pytest.mark.parametrize("action", SENSITIVE)
async def test_an_approved_request_runs(
    action: str,
    tenants: tuple[UUID, UUID],
    redis_database: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ran = await _attempt(tenants[0], action, {"status": "approved"}, monkeypatch)
    assert ran == [action]
