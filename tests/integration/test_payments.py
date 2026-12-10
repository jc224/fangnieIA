"""Payment links: nothing without an approval, nothing paid without Djomy's confirmation."""

import json
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import uuid4

import httpx
import pytest
import respx
from sqlalchemy import select, update

from app import worker
from app.config import get_settings
from app.connectors import djomy
from app.connectors.djomy import Djomy, FakeDjomy, LinkRequest
from app.connectors.whatsapp import FakeWhatsApp
from app.core import approvals, billing, llm, payments, quote_pdf
from app.core.errors import PaymentProviderFailed, SubscriptionSuspended
from app.db import platform_session, tenant_session
from app.models import ApprovalRequest, Invoice, Payment, Tenant, WebhookEvent
from tests.conftest import LogIn
from tests.integration import test_quotes as quotes_kit
from tests.integration import test_replies as kit
from tests.integration.test_meta_webhooks import run_worker

claude = kit.claude
facebook = kit.facebook
page = kit.page
readable_tokens = kit.readable_tokens
clean_pages = kit.clean_pages
rendered = quotes_kit.rendered
whatsapp = quotes_kit.whatsapp

URL = "/webhooks/djomy"
SUBSCRIPTION = "/api/v1/subscription"


@pytest.fixture
def messages(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    sent: list[str] = []

    async def send_message(self: FakeWhatsApp, phone: str, text: str) -> None:
        sent.append(text)

    monkeypatch.setattr(FakeWhatsApp, "send_message", send_message)
    return sent


@pytest.fixture
async def quote(
    page: kit.Page, claude: kit.FakeClaude, whatsapp: list[tuple[Any, ...]], rendered: list[str]
) -> dict[str, Any]:
    """A validated quote of 3 500 000 GNF, with a 50 % deposit, sent to a prospect."""
    site = await quotes_kit._product(page, **quotes_kit.SITE)
    await quotes_kit._write(page, "Je veux un site")
    made = await quotes_kit._quote(page, await quotes_kit._lead(page), (site, 1))
    assert await kit.approve(page, await quotes_kit._quote_request(page)) == "executed"
    return made


async def _ask(page: kit.Page, quote: dict[str, Any], part: str) -> httpx.Response:
    url = f"/api/v1/quotes/{quote['id']}/payment-link"
    response = await page.client.post(url, json={"part": part})
    await run_worker()
    return response


async def _request(page: kit.Page, action: str) -> ApprovalRequest:
    found = await kit.requests(page.tenant_id)
    matching = [one for one in found if one.action_type == action]
    return max(matching, key=lambda one: one.created_at)


async def _payments(page: kit.Page) -> list[Payment]:
    async with tenant_session(page.tenant_id) as db:
        return list(await db.scalars(select(Payment).order_by(Payment.created_at)))


async def _link(page: kit.Page, quote: dict[str, Any], part: str = "total") -> Payment:
    assert (await _ask(page, quote, part)).is_success
    request = await _request(page, payments.CREATE_PAYMENT_LINK)
    assert await kit.approve(page, request) == "executed"
    return (await _payments(page))[-1]


def _notification(reference: str, event: str = "payment.success") -> bytes:
    body = {"eventType": event, "eventId": str(uuid4()), "paymentLinkReference": reference}
    return json.dumps(body).encode()


async def _notify(page: kit.Page, body: bytes, secret: str = "") -> int:
    secret = secret or get_settings().djomy_secret
    headers = {"X-Webhook-Signature": djomy.sign_webhook(body, secret)}
    response = await page.client.post(URL, content=body, headers=headers)
    await run_worker()
    return response.status_code


async def _state(page: kit.Page) -> tuple[str, str]:
    [one] = (await page.client.get("/api/v1/quotes")).json()
    [lead] = (await page.client.get("/api/v1/leads")).json()
    return one["status"], lead["stage"]


async def test_no_link_exists_before_the_approval(
    page: kit.Page, quote: dict[str, Any], messages: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    created: list[LinkRequest] = []
    create = FakeDjomy.create_link

    async def spy(self: FakeDjomy, request: LinkRequest) -> djomy.PaymentLink:
        created.append(request)
        return await create(self, request)

    monkeypatch.setattr(FakeDjomy, "create_link", spy)
    forged = {"part": "total", "amount_gnf": 1}
    url = f"/api/v1/quotes/{quote['id']}/payment-link"
    assert (await page.client.post(url, json=forged)).status_code == 422
    assert (await _ask(page, quote, "total")).is_success
    request = await _request(page, payments.CREATE_PAYMENT_LINK)

    await worker.execute_approval_task({}, page.tenant_id, request.id)
    await approvals.sweep()
    await run_worker()
    assert (created, messages, await _payments(page)) == ([], [], [])
    assert (await _ask(page, quote, "total")).status_code == 409

    assert await kit.approve(page, request) == "executed"
    [link] = await _payments(page)
    assert [one.amount_gnf for one in created] == [3_500_000]
    assert (link.status, link.amount_gnf, link.currency) == ("pending", 3_500_000, "GNF")
    [sent] = messages
    assert quote_pdf.format_gnf(3_500_000) in sent and link.payment_url and link.payment_url in sent
    assert (await _ask(page, quote, "total")).status_code == 409


async def test_a_refused_request_creates_no_link(
    page: kit.Page, quote: dict[str, Any], messages: list[str]
) -> None:
    assert (await _ask(page, quote, "deposit")).is_success
    request = await _request(page, payments.CREATE_PAYMENT_LINK)
    assert (await page.client.post(f"/api/v1/approvals/{request.id}/reject")).is_success

    assert (messages, await _payments(page)) == ([], [])
    assert (await _ask(page, quote, "deposit")).is_success


async def test_an_interrupted_creation_does_not_block_the_quote(
    page: kit.Page, quote: dict[str, Any]
) -> None:
    assert (await _ask(page, quote, "total")).is_success
    request = await _request(page, payments.CREATE_PAYMENT_LINK)
    async with tenant_session(page.tenant_id) as db:
        started = datetime.now(UTC) - payments.CREATION_TIMEOUT
        await db.execute(
            update(ApprovalRequest)
            .where(ApprovalRequest.id == request.id)
            .values(status="approved", executed_at=started)
        )

    assert (await _ask(page, quote, "total")).is_success


async def test_a_signed_notification_marks_paid_once_djomy_confirms(
    page: kit.Page, quote: dict[str, Any], messages: list[str]
) -> None:
    link = await _link(page, quote)
    assert link.provider_ref

    # Djomy has received nothing: the notification alone proves nothing.
    assert await _notify(page, _notification(link.provider_ref)) == 200
    assert (await _payments(page))[0].status == "pending"

    await FakeDjomy().pay(link.provider_ref, "mtn_momo")
    body = _notification(link.provider_ref)
    assert await _notify(page, body, "wrong-secret") == 403
    assert (await _payments(page))[0].status == "pending"

    assert await _notify(page, body) == 200
    assert await _notify(page, body) == 200
    assert await _notify(page, _notification(link.provider_ref)) == 200

    [paid] = await _payments(page)
    assert (paid.status, paid.method, paid.paid_at is not None) == ("paid", "mtn_momo", True)
    assert await _state(page) == ("paid", "won")
    receipts = [
        one
        for one in await kit.requests(page.tenant_id)
        if one.action_type == payments.SEND_RECEIPT
    ]
    [receipt] = receipts
    assert len(messages) == 1
    assert await kit.approve(page, receipt) == "executed"
    assert quote_pdf.format_gnf(3_500_000) in messages[-1] and len(messages) == 2

    async with platform_session() as db:
        stored = list(
            await db.scalars(
                select(WebhookEvent).where(
                    WebhookEvent.source == "djomy", WebhookEvent.tenant_id == page.tenant_id
                )
            )
        )
    assert len(stored) == 3 and all(one.processed_at for one in stored)


@pytest.mark.parametrize(
    "change", [{"paidAmount": 1000}, {"status": "PENDING"}, {"currency": "FCFA"}]
)
async def test_an_incomplete_payment_is_not_accepted(
    page: kit.Page,
    quote: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
    change: dict[str, Any],
) -> None:
    link = await _link(page, quote)
    record = {"transactionId": "t-1", "status": "SUCCESS", "paidAmount": 3_500_000}
    record |= {"currency": "GNF"} | change

    async def link_payments(self: FakeDjomy, reference: str) -> list[djomy.ReceivedPayment]:
        return [djomy._received(record)]

    monkeypatch.setattr(FakeDjomy, "link_payments", link_payments)
    assert link.provider_ref
    await _notify(page, _notification(link.provider_ref))

    assert (await _payments(page))[0].status == "pending"
    assert await _state(page) == ("sent", "quote_sent")


async def test_deposit_then_balance_come_from_the_quote(
    page: kit.Page, quote: dict[str, Any]
) -> None:
    deposit = await _link(page, quote, "deposit")
    assert deposit.amount_gnf == 1_750_000 and deposit.provider_ref
    await FakeDjomy().pay(deposit.provider_ref, "orange_money")
    await _notify(page, _notification(deposit.provider_ref))
    assert await _state(page) == ("accepted", "won")
    assert (await _ask(page, quote, "deposit")).status_code == 409

    balance = await _link(page, quote, "total")
    assert balance.amount_gnf == 1_750_000 and balance.provider_ref
    await FakeDjomy().pay(balance.provider_ref, "paycard")
    # No notification this time: the scheduled check finds the payment.
    await worker.reconcile_payments_task({})
    await run_worker()

    assert (await _state(page))[0] == "paid"
    listed = (await page.client.get("/api/v1/payments")).json()
    assert [one["status"] for one in listed] == ["paid", "paid"]
    assert (await _ask(page, quote, "total")).status_code == 409


async def test_an_expired_link_is_closed(
    page: kit.Page, quote: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    link = await _link(page, quote)
    async with tenant_session(page.tenant_id) as db:
        past = datetime.now(UTC) - timedelta(minutes=1)
        await db.execute(update(Payment).where(Payment.id == link.id).values(expires_at=past))

    async def unavailable(self: FakeDjomy, reference: str) -> list[djomy.ReceivedPayment]:
        raise PaymentProviderFailed

    with monkeypatch.context() as broken:
        broken.setattr(FakeDjomy, "link_payments", unavailable)
        await payments.reconcile()
    assert (await _payments(page))[0].status == "pending"

    await payments.reconcile()

    assert (await _payments(page))[0].status == "failed"
    assert (await _ask(page, quote, "total")).is_success


async def test_a_quote_of_another_tenant_cannot_be_paid(
    page: kit.Page, quote: dict[str, Any], tenants: tuple[Any, Any], log_in_as: LogIn
) -> None:
    await _link(page, quote)
    await log_in_as(tenants[1])

    assert (await _ask(page, quote, "total")).status_code == 404
    assert (await page.client.get("/api/v1/payments")).json() == []


async def test_the_owner_pays_the_subscription(page: kit.Page, log_in_as: LogIn) -> None:
    await _plan(page, "pro")
    overview = (await page.client.get(SUBSCRIPTION)).json()
    [invoice] = overview["invoices"]
    assert (overview["price_gnf"], invoice["amount_gnf"], invoice["status"]) == (
        350_000,
        350_000,
        "due",
    )
    pay = f"{SUBSCRIPTION}/invoices/{invoice['id']}/pay"

    response = await page.client.post(pay, json={"method": "orange_money"})
    assert response.is_success, response.text
    assert response.json()["invoices"][0]["creating_link"]
    assert (await page.client.post(pay, json={"method": "paycard"})).status_code == 409
    await run_worker()

    [request] = await kit.requests(page.tenant_id)
    assert (request.status, request.decided_by is not None) == ("executed", True)
    [link] = await _payments(page)
    [shown] = (await page.client.get(SUBSCRIPTION)).json()["invoices"]
    assert shown["payment_url"] == link.payment_url and link.provider_ref
    await FakeDjomy().pay(link.provider_ref, "orange_money")
    await _notify(page, _notification(link.provider_ref))

    [paid] = (await page.client.get(SUBSCRIPTION)).json()["invoices"]
    assert (paid["status"], paid["method"], paid["payment_url"]) == ("paid", "orange_money", None)
    await log_in_as(page.tenant_id, "member")
    assert (await page.client.get(SUBSCRIPTION)).status_code == 403
    assert (await page.client.post(pay, json={"method": "paycard"})).status_code == 403


async def _plan(page: kit.Page, plan: str) -> None:
    async with tenant_session(page.tenant_id) as db:
        await db.execute(update(Tenant).where(Tenant.id == page.tenant_id).values(plan=plan))


async def test_an_unpaid_invoice_suspends_the_agents_after_seven_days(
    page: kit.Page, claude: kit.FakeClaude, monkeypatch: pytest.MonkeyPatch
) -> None:
    await _plan(page, "essential")

    async def ask() -> str:
        return await llm.complete(
            page.tenant_id,
            agent="sales",
            purpose="test",
            system="Test",
            messages=[{"role": "user", "content": "Bonjour"}],
        )

    async def status(age: timedelta) -> str:
        async with tenant_session(page.tenant_id) as db:
            await db.execute(update(Invoice).values(created_at=datetime.now(UTC) - age))
        await billing.run_daily()
        [invoice] = (await page.client.get(SUBSCRIPTION)).json()["invoices"]
        return str(invoice["status"])

    await billing.run_daily()
    assert await status(timedelta(days=6)) == "due"
    assert await status(timedelta(days=8)) == "overdue"
    assert not get_settings().subscription_suspension

    monkeypatch.setattr(get_settings(), "subscription_suspension", True)
    with pytest.raises(SubscriptionSuspended):
        await ask()


async def test_a_free_plan_has_no_invoice(page: kit.Page) -> None:
    overview = (await page.client.get(SUBSCRIPTION)).json()

    assert (overview["price_gnf"], overview["invoices"]) == (None, [])


@respx.mock
async def test_the_real_connector_follows_the_documented_api() -> None:
    base = "https://sandbox-api.djomy.africa"
    auth = respx.post(f"{base}/v1/auth").mock(
        return_value=httpx.Response(201, json={"data": {"accessToken": "token"}})
    )
    created = {"paymentLinkReference": "L-1", "paymentPageUrl": "https://pay.test/L-1"}
    create = respx.post(f"{base}/v1/links").mock(
        return_value=httpx.Response(201, json={"data": created})
    )
    paid = {"transactionId": "t-1", "status": "SUCCESS", "paidAmount": 5000.0}
    paid |= {"currency": "GNF", "paymentMethod": "OM"}
    respx.get(f"{base}/v1/links/L-1").mock(
        return_value=httpx.Response(200, json={"data": {"payments": [paid]}})
    )
    expires = datetime(2026, 12, 20, 10, 30, tzinfo=UTC)
    connector = Djomy()

    link = await connector.create_link(
        LinkRequest(5000, "Devis D-1", "ref", expires, ["orange_money"])
    )
    [received] = await connector.link_payments(link.reference)

    assert link.url == "https://pay.test/L-1"
    assert (received.amount, received.method) == (5000, "orange_money")
    client_id, signature = auth.calls.last.request.headers["X-API-KEY"].split(":")
    assert (client_id, len(signature)) == ("test-djomy-id", 64)
    assert create.calls.last.request.headers["Authorization"] == "Bearer token"
    assert json.loads(create.calls.last.request.content) == {
        "countryCode": "GN",
        "amountToPay": 5000,
        "linkName": "Devis D-1",
        "description": "Devis D-1",
        "usageType": "UNIQUE",
        "merchantReference": "ref",
        "expiresAt": "2026-12-20T10:30:00Z",
        "allowedPaymentMethods": ["OM"],
    }

    respx.get(f"{base}/v1/links/L-2").mock(return_value=httpx.Response(500, json={}))
    with pytest.raises(PaymentProviderFailed):
        await connector.link_payments("L-2")
