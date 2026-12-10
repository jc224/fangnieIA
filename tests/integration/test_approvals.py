from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

import pytest
from arq import Worker
from httpx import AsyncClient
from sqlalchemy import select, update

from app.config import get_settings
from app.core import approvals
from app.db import tenant_session
from app.models import ApprovalRequest, Event
from app.worker import WorkerSettings
from tests.conftest import LogIn

ACTION = "send_invoice"


@pytest.fixture
def sent() -> Iterator[list[str]]:
    """Register an executor standing for a sensitive action and collect what it sends."""
    texts: list[str] = []

    async def send(tenant_id: UUID, params: dict[str, Any], text: str) -> None:
        texts.append(text)

    approvals.register(ACTION)(send)
    yield texts
    approvals._executors.pop(ACTION)


async def request_quote(tenant_id: UUID, action_type: str = ACTION) -> UUID:
    return await approvals.request_approval(
        tenant_id, agent="sales", action_type=action_type, target_label="Client", draft="Brouillon"
    )


async def run_worker() -> None:
    worker = Worker(
        functions=WorkerSettings.functions,
        redis_settings=WorkerSettings.redis_settings,
        burst=True,
        poll_delay=0.01,
    )
    await worker.async_run()
    await worker.close()


async def status_of(tenant_id: UUID, approval_id: UUID) -> str:
    return (await approvals.get_request(tenant_id, approval_id)).status


async def event_types(tenant_id: UUID) -> list[str]:
    async with tenant_session(tenant_id) as db:
        return list(await db.scalars(select(Event.type).order_by(Event.id)))


async def expire(tenant_id: UUID, approval_id: UUID) -> None:
    async with tenant_session(tenant_id) as db:
        await db.execute(
            update(ApprovalRequest)
            .where(ApprovalRequest.id == approval_id)
            .values(expires_at=datetime.now(UTC) - timedelta(minutes=1))
        )


async def test_approval_from_the_api_is_executed_once_by_the_worker(
    client: AsyncClient,
    tenants: tuple[UUID, UUID],
    log_in_as: LogIn,
    sent: list[str],
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level("INFO")
    await log_in_as(tenants[0])
    approval_id = await request_quote(tenants[0])
    url = f"/api/v1/approvals/{approval_id}"

    assert (await client.patch(url, json={"text": "Corrigé"})).json()["status"] == "pending"
    await run_worker()
    assert sent == []
    assert "/validations?demande=" in caplog.text

    assert (await client.post(f"{url}/approve", json={})).json()["status"] == "approved"
    await run_worker()
    await approvals.execute_approved(tenants[0], approval_id)

    assert sent == ["Corrigé"]
    assert await status_of(tenants[0], approval_id) == "executed"
    assert await event_types(tenants[0]) == [
        "approval.requested",
        "approval.edited",
        "approval.decided",
        "approval.executed",
    ]
    assert (await client.post(f"{url}/approve", json={})).status_code == 409
    assert (await client.get("/api/v1/approvals")).json() == []
    history = (await client.get("/api/v1/approvals?view=history")).json()
    assert [(item["id"], item["text"]) for item in history] == [(str(approval_id), "Corrigé")]


async def test_nothing_runs_while_pending_rejected_or_expired(
    client: AsyncClient, tenants: tuple[UUID, UUID], log_in_as: LogIn, sent: list[str]
) -> None:
    tenant = tenants[0]
    await log_in_as(tenant)
    pending, rejected, expired = [await request_quote(tenant) for _ in range(3)]
    await client.post(f"/api/v1/approvals/{rejected}/reject")
    await expire(tenant, expired)
    late = await client.post(f"/api/v1/approvals/{expired}/approve", json={})

    await approvals.sweep()
    for approval_id in (pending, rejected, expired):
        await approvals.execute_approved(tenant, approval_id)
    await run_worker()

    assert (late.status_code, sent) == (409, [])
    assert await status_of(tenant, expired) == "expired"


async def test_other_tenant_cannot_see_or_decide(
    client: AsyncClient, tenants: tuple[UUID, UUID], log_in_as: LogIn, sent: list[str]
) -> None:
    approval_id = await request_quote(tenants[0])
    await log_in_as(tenants[1])
    url = f"/api/v1/approvals/{approval_id}"

    assert (await client.get("/api/v1/approvals")).json() == []
    assert (await client.get(url)).status_code == 404
    assert (await client.patch(url, json={"text": "x"})).status_code == 404
    assert (await client.post(f"{url}/approve", json={})).status_code == 404
    assert (await client.post(f"{url}/reject")).status_code == 404
    await approvals.execute_approved(tenants[1], approval_id)
    assert sent == []


async def test_decisions_require_a_session_and_the_csrf_token(
    client: AsyncClient, tenants: tuple[UUID, UUID], log_in_as: LogIn
) -> None:
    approval_id = await request_quote(tenants[0])
    url = f"/api/v1/approvals/{approval_id}/approve"
    assert (await client.post(url, json={})).status_code == 401

    await log_in_as(tenants[0])
    del client.headers["X-CSRF-Token"]
    assert (await client.post(url, json={})).status_code == 403
    assert await status_of(tenants[0], approval_id) == "pending"


async def test_signed_link_is_checked(
    client: AsyncClient, tenants: tuple[UUID, UUID], log_in_as: LogIn
) -> None:
    await log_in_as(tenants[0])
    approval_id = await request_quote(tenants[0])
    signature = approvals.signed_link(tenants[0], approval_id).split("signature=")[1]
    url = f"/api/v1/approvals/{approval_id}"

    assert (await client.get(url, params={"signature": signature})).status_code == 200
    assert (await client.get(url, params={"signature": signature + "0"})).status_code == 403
    assert (await client.get(url, params={"signature": "abc"})).status_code == 403


@pytest.mark.parametrize(("variable", "value"), [("APP_ENV", "prod"), ("CONNECTORS_MODE", "live")])
async def test_action_without_executor_is_never_simulated_for_real(
    tenants: tuple[UUID, UUID],
    redis_database: None,
    monkeypatch: pytest.MonkeyPatch,
    variable: str,
    value: str,
) -> None:
    approval_id = await request_quote(tenants[0], "create_payment_link")
    async with tenant_session(tenants[0]) as db:
        await db.execute(update(ApprovalRequest).values(status="approved"))
    monkeypatch.setenv(variable, value)
    get_settings.cache_clear()
    try:
        await approvals.execute_approved(tenants[0], approval_id)
    finally:
        monkeypatch.undo()
        get_settings.cache_clear()

    assert await status_of(tenants[0], approval_id) == "failed"
