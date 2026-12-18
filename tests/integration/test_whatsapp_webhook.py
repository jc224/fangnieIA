"""WhatsApp texts reach the platform through the app webhook, then follow the Messenger path."""

import json
import time
from collections.abc import Iterator
from typing import Any
from uuid import uuid4

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.config import get_settings
from app.core import replies
from app.core.inbound import parse_whatsapp_entry
from app.db import platform_session
from app.models import WebhookEvent
from tests.integration import test_replies as kit
from tests.integration.test_meta_webhooks import URL, run_worker, signed
from tests.integration.test_sales import PHONE

claude = kit.claude
page = kit.page
readable_tokens = kit.readable_tokens
clean_pages = kit.clean_pages

NUMBER = "106540352242922"


@pytest.fixture(autouse=True)
def whatsapp_number(monkeypatch: pytest.MonkeyPatch, page: kit.Page) -> Iterator[None]:
    monkeypatch.setenv("WHATSAPP_PHONE_NUMBER_ID", NUMBER)
    monkeypatch.setenv("WHATSAPP_TENANT_SLUG", str(page.tenant_id))
    get_settings.cache_clear()
    yield
    monkeypatch.undo()
    get_settings.cache_clear()


def text_message(content: str, wamid: str, kind: str = "text", age: int = 0) -> dict[str, Any]:
    message: dict[str, Any] = {
        "from": PHONE.removeprefix("+"),
        "id": wamid,
        "timestamp": str(int(time.time()) - age),
        "type": kind,
    }
    if kind == "text":
        message["text"] = {"body": content}
    return message


def notification(entry_id: str, value: dict[str, Any], number: str = NUMBER) -> dict[str, Any]:
    metadata = {"display_phone_number": "224620000000", "phone_number_id": number}
    contact = {"profile": {"name": "Fanta"}, "wa_id": PHONE.removeprefix("+")}
    full = {"messaging_product": "whatsapp", "metadata": metadata, "contacts": [contact], **value}
    return {
        "object": "whatsapp_business_account",
        "entry": [{"id": entry_id, "changes": [{"field": "messages", "value": full}]}],
    }


async def deliver(client: AsyncClient, payload: dict[str, Any]) -> None:
    body = json.dumps(payload).encode()
    assert (await client.post(URL, content=body, headers=signed(body))).status_code == 200


async def test_a_text_becomes_a_prospect_and_a_draft_waiting_for_validation(
    page: kit.Page, claude: kit.FakeClaude
) -> None:
    payload = notification(uuid4().hex, {"messages": [text_message("C'est combien ?", "wamid.1")]})
    await deliver(page.client, payload)
    await deliver(page.client, payload)
    await run_worker()

    [item] = await kit.interactions(page.tenant_id)
    assert (item.kind, item.author_external_id, item.author_name) == (
        "whatsapp",
        PHONE.removeprefix("+"),
        "Fanta",
    )
    assert (item.external_id, item.account_id, item.text) == ("wamid.1", None, "C'est combien ?")
    [request] = await kit.requests(page.tenant_id)
    assert (request.agent, request.status) == ("sales", "pending")
    assert request.action_type == replies.REPLY_MESSAGE
    response = await page.client.get("/api/v1/leads")
    assert [lead["source"] for lead in response.json()] == ["whatsapp"]


async def test_statuses_other_types_and_other_numbers_are_ignored(
    page: kit.Page, claude: kit.FakeClaude
) -> None:
    status = {"statuses": [{"id": "wamid.9", "status": "delivered", "timestamp": "1749416383"}]}
    image = {"messages": [text_message("", "wamid.2", kind="image")]}
    elsewhere = notification(uuid4().hex, {"messages": [text_message("Bonjour", "wamid.3")]}, "1")
    for payload in (notification(uuid4().hex, status), notification(uuid4().hex, image), elsewhere):
        await deliver(page.client, payload)
    await run_worker()

    assert await kit.interactions(page.tenant_id) == []
    assert await kit.requests(page.tenant_id) == []


async def test_a_number_without_tenant_is_recorded_as_unknown(
    page: kit.Page, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("WHATSAPP_TENANT_SLUG", "")
    get_settings.cache_clear()
    entry_id = uuid4().hex
    await deliver(
        page.client, notification(entry_id, {"messages": [text_message("Hi", "wamid.4")]})
    )
    await run_worker()

    assert await kit.interactions(page.tenant_id) == []
    async with platform_session() as session:
        query = select(WebhookEvent).where(
            WebhookEvent.payload["entry"]["id"].as_string() == entry_id
        )
        [event] = await session.scalars(query)
    assert (event.source, event.tenant_id, event.error) == ("whatsapp", None, "unknown_account")


@pytest.mark.parametrize("headers", [{}, signed(b"other body"), signed(b"{}", "wrong-secret")])
async def test_unsigned_whatsapp_notification_is_rejected(
    client: AsyncClient, headers: dict[str, str]
) -> None:
    body = json.dumps(notification("1", {"messages": []})).encode()
    assert (await client.post(URL, content=body, headers=headers)).status_code == 403


def test_a_malformed_element_does_not_hide_the_others() -> None:
    good = text_message("Bonjour", "wamid.5")
    value = {"metadata": {"phone_number_id": NUMBER}, "messages": [{"type": "text"}, good]}
    entry = {"id": "1", "changes": [{"field": "messages", "value": value}, "oops"]}
    assert [item.external_id for item in parse_whatsapp_entry(entry, NUMBER)] == ["wamid.5"]
