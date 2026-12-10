import hashlib
import hmac
import json
from typing import Any
from uuid import UUID, uuid4

import pytest
from arq import Worker
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.exc import DBAPIError

from app.db import platform_session, tenant_session
from app.models import SocialAccount, WebhookEvent
from app.worker import WorkerSettings

URL = "/webhooks/meta"
SECRET = "test-app-secret"


def signed(body: bytes, secret: str = SECRET) -> dict[str, str]:
    digest = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return {"X-Hub-Signature-256": f"sha256={digest}"}


async def run_worker() -> None:
    worker = Worker(
        functions=WorkerSettings.functions,
        redis_settings=WorkerSettings.redis_settings,
        burst=True,
        poll_delay=0.01,
    )
    await worker.async_run()
    await worker.close()


async def add_page(tenant_id: UUID) -> str:
    page_id = uuid4().hex
    async with tenant_session(tenant_id) as db:
        db.add(
            SocialAccount(
                tenant_id=tenant_id,
                platform="facebook",
                external_id=page_id,
                name="Page",
                access_token_enc=b"token",
            )
        )
    return page_id


async def events_of(page_id: str) -> list[WebhookEvent]:
    async with platform_session() as session:
        query = select(WebhookEvent).where(
            WebhookEvent.payload["entry"]["id"].as_string() == page_id
        )
        return list(await session.scalars(query))


async def test_verification_returns_the_challenge(client: AsyncClient) -> None:
    params: dict[str, Any] = {
        "hub.mode": "subscribe",
        "hub.verify_token": "test-verify-token",
        "hub.challenge": "1158201444",
    }
    response = await client.get(URL, params=params)
    assert (response.status_code, response.text) == (200, "1158201444")

    wrong = await client.get(URL, params={**params, "hub.verify_token": "wrong"})
    assert wrong.status_code == 403


async def test_each_entry_is_stored_once_and_given_to_its_tenant(
    client: AsyncClient, tenants: tuple[UUID, UUID]
) -> None:
    first, second = [await add_page(tenant_id) for tenant_id in tenants]
    unknown = uuid4().hex
    entries = [{"id": page_id, "time": 1} for page_id in (first, second, unknown)]
    body = json.dumps({"object": "page", "entry": entries}).encode()

    for _ in range(2):
        assert (await client.post(URL, content=body, headers=signed(body))).status_code == 200
    [waiting] = await events_of(first)
    assert (waiting.tenant_id, waiting.processed_at) == (None, None)
    await run_worker()

    for page_id, tenant_id in zip((first, second, unknown), (*tenants, None), strict=True):
        [event] = await events_of(page_id)
        assert event.tenant_id == tenant_id
        assert event.processed_at is not None
        assert event.error == (None if tenant_id else "unknown_account")


@pytest.mark.parametrize("headers", [{}, signed(b"other body"), signed(b"{}", "wrong-secret")])
async def test_bad_signature_is_rejected(client: AsyncClient, headers: dict[str, str]) -> None:
    assert (await client.post(URL, content=b"{}", headers=headers)).status_code == 403


async def test_signed_but_unreadable_notification_is_rejected(client: AsyncClient) -> None:
    for body in (b"not json", b"{}", b"[]"):
        assert (await client.post(URL, content=body, headers=signed(body))).status_code == 400


async def test_platform_role_cannot_read_the_tokens(tenants: tuple[UUID, UUID]) -> None:
    with pytest.raises(DBAPIError, match="permission denied"):
        async with platform_session() as session:
            await session.execute(select(SocialAccount.access_token_enc))
