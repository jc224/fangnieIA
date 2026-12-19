"""Catalog and quotes: prices only from the catalog, nothing sent without an approval."""

from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import uuid4

import httpx
import pytest
import respx
from anthropic.types import Message

from app import worker
from app.connectors.meta import FakeMeta, Meta
from app.connectors.whatsapp import FakeWhatsApp
from app.core import approvals, inbound, quote_pdf
from app.models import ApprovalRequest
from tests.conftest import LogIn
from tests.integration import test_replies as kit

claude = kit.claude
facebook = kit.facebook
page = kit.page
readable_tokens = kit.readable_tokens
clean_pages = kit.clean_pages

PHONE = "+224620000098"
PDF = b"%PDF-1.7 test"
PRODUCTS = "/api/v1/catalog/products"
SITE = {"name": "Site web vitrine", "unit_price_gnf": 3_500_000}
UPKEEP = {"name": "Maintenance", "unit": "mensuel", "unit_price_gnf": 250_000}


@pytest.fixture(autouse=True)
def rendered(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """The HTML given to WeasyPrint, whose system libraries are not on every machine."""
    pages: list[str] = []

    def render(html: str) -> bytes:
        pages.append(html)
        return PDF

    monkeypatch.setattr(quote_pdf, "render", render)
    return pages


@pytest.fixture
def whatsapp(monkeypatch: pytest.MonkeyPatch) -> list[tuple[Any, ...]]:
    sent: list[tuple[Any, ...]] = []

    async def send_document(
        self: FakeWhatsApp, phone: str, name: str, content: bytes, caption: str
    ) -> None:
        sent.append((phone, name, content, caption))

    monkeypatch.setattr(FakeWhatsApp, "send_document", send_document)
    return sent


async def _product(page: kit.Page, **values: Any) -> str:
    response = await page.client.post(PRODUCTS, json=values)
    assert response.is_success, response.text
    return str(response.json()["id"])


async def _write(page: kit.Page, text: str) -> None:
    await inbound.receive_whatsapp(page.tenant_id, PHONE, "Fanta", text)
    await kit.run_worker()


async def _lead(page: kit.Page) -> str:
    [lead] = (await page.client.get("/api/v1/leads")).json()
    return str(lead["id"])


async def _quote(page: kit.Page, lead_id: str, *items: tuple[str, int]) -> dict[str, Any]:
    lines = [{"product_id": product, "quantity": quantity} for product, quantity in items]
    response = await page.client.post("/api/v1/quotes", json={"lead_id": lead_id, "lines": lines})
    assert response.is_success, response.text
    await kit.run_worker()
    return response.json()


async def _quote_request(page: kit.Page) -> ApprovalRequest:
    found = await kit.requests(page.tenant_id)
    quotes = [one for one in found if one.action_type == "send_quote"]
    return max(quotes, key=lambda one: one.created_at)


async def _status(page: kit.Page) -> str:
    return str((await page.client.get("/api/v1/quotes")).json()[0]["status"])


async def test_a_quote_uses_catalog_prices_and_the_settings_of_the_tenant(
    page: kit.Page, claude: kit.FakeClaude, rendered: list[str]
) -> None:
    settings = {
        "issuer_name": "JeunesCodeurs",
        "issuer_address": "Lambanyi, Conakry",
        "validity_days": 10,
        "deposit_percent": 30,
        "color": "#0a7f4b",
    }
    response = await page.client.put("/api/v1/catalog/quote-settings", json=settings)
    assert response.is_success
    site = await _product(page, **SITE)
    upkeep = await _product(page, **UPKEEP)
    await _write(page, "Je veux un site")
    lead_id = await _lead(page)

    forged = {"product_id": site, "quantity": 1, "unit_price_gnf": 1}
    body = {"lead_id": lead_id, "lines": [forged]}
    assert (await page.client.post("/api/v1/quotes", json=body)).status_code == 422

    first = await _quote(page, lead_id, (site, 1), (upkeep, 3))
    second = await _quote(page, lead_id, (upkeep, 1))

    year = datetime.now(UTC).year
    assert [first["number"], second["number"]] == [f"D-{year}-0001", f"D-{year}-0002"]
    assert (first["total_gnf"], first["deposit_gnf"]) == (4_250_000, 1_275_000)
    until = datetime.now(UTC).date() + timedelta(days=10)
    assert first["valid_until"] == until.isoformat()
    for expected in ("JeunesCodeurs", "Lambanyi, Conakry", "#0a7f4b", "Fanta", "(30 %)"):
        assert expected in rendered[0]
    download = await page.client.get(first["pdf_url"])
    assert (download.content, download.headers["content-type"]) == (PDF, "application/pdf")
    request = await _quote_request(page)
    shown = (await page.client.get(f"/api/v1/approvals/{request.id}")).json()
    assert shown["quote_url"] == second["pdf_url"]


async def test_a_quote_is_only_sent_once_approved(
    page: kit.Page, claude: kit.FakeClaude, whatsapp: list[tuple[Any, ...]]
) -> None:
    site = await _product(page, **SITE)
    await _write(page, "Je veux un site")
    quote = await _quote(page, await _lead(page), (site, 1))
    request = await _quote_request(page)

    await worker.execute_approval_task({}, page.tenant_id, request.id)
    await approvals.sweep()
    await kit.run_worker()
    assert whatsapp == []

    assert await kit.approve(page, request) == "executed"
    [(phone, name, content, caption)] = whatsapp
    assert (phone, name, content) == (PHONE, f"{quote['number']}.pdf", PDF)
    assert "3 500 000 GNF" in caption
    [lead] = (await page.client.get("/api/v1/leads")).json()
    assert (await _status(page), lead["stage"]) == ("sent", "quote_sent")


async def test_a_quote_goes_to_messenger_as_a_file(
    page: kit.Page,
    claude: kit.FakeClaude,
    facebook: kit.Spy,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    files: list[tuple[str, str, bytes]] = []

    async def send_file(
        self: FakeMeta, page_id: str, token: str, to: str, name: str, content: bytes, mime: str
    ) -> None:
        files.append((to, mime, content))

    monkeypatch.setattr(FakeMeta, "send_file", send_file)
    site = await _product(page, **SITE)
    await page.receive(page.message("Je veux un site", "person-1"))
    await _quote(page, await _lead(page), (site, 1))
    assert files == []

    assert await kit.approve(page, await _quote_request(page)) == "executed"
    assert files == [("person-1", "application/pdf", PDF)]
    assert [one[0] for one in facebook.sent] == ["reply_message"]


async def test_a_refused_or_stopped_quote_is_never_sent(
    page: kit.Page, claude: kit.FakeClaude, whatsapp: list[tuple[Any, ...]]
) -> None:
    site = await _product(page, **SITE)
    await _write(page, "Je veux un site")
    lead_id = await _lead(page)
    await _quote(page, lead_id, (site, 1))
    refused = await _quote_request(page)
    assert (await page.client.post(f"/api/v1/approvals/{refused.id}/reject")).is_success
    assert await _status(page) == "cancelled"

    await _quote(page, lead_id, (site, 1))
    stopped = await _quote_request(page)
    await _write(page, "STOP")

    assert await kit.approve(page, stopped) == "failed"
    assert (await _status(page), whatsapp) == ("failed", [])


@pytest.mark.parametrize(
    "invented",
    ["Le site coûte 900 000 GNF.", "Comptez environ 2 millions.", "Ce sera 450000 par mois."],
)
async def test_an_invented_price_is_blocked_and_handed_over(
    page: kit.Page, claude: kit.FakeClaude, invented: str
) -> None:
    await _product(page, **SITE)
    claude.answers = [invented]
    await _write(page, "C'est combien ?")
    await page.receive(page.comment("C'est combien ?"))

    assert await kit.requests(page.tenant_id) == []
    found = await kit.interactions(page.tenant_id)
    assert [(one.status, one.escalation_reason, one.reply_draft) for one in found] == [
        ("escalated", "unknown_amount", None)
    ] * 2


async def test_a_catalog_price_may_be_proposed(page: kit.Page, claude: kit.FakeClaude) -> None:
    await _product(page, **SITE)
    claude.answers = ["Le site est à 3 500 000 GNF."]
    await _write(page, "C'est combien ?")

    [request] = await kit.requests(page.tenant_id)
    assert "3 500 000 GNF" in request.draft


async def test_a_plain_amount_is_grouped_in_the_draft(
    page: kit.Page, claude: kit.FakeClaude
) -> None:
    await _product(page, **SITE)
    claude.answers = ["Le site est à 3500000 GNF."]
    await _write(page, "C'est combien ?")

    [request] = await kit.requests(page.tenant_id)
    assert "3\u00a0500\u00a0000 GNF" in request.draft


class Seller(kit.FakeClaude):
    """The sales agent looks the product up, reads its price and prepares the quote."""

    def __init__(self, product_id: str) -> None:
        super().__init__()
        self.steps = [
            ("chercher_produit", {"query": "site"}),
            ("obtenir_prix", {"product_id": product_id}),
            ("generer_devis", {"lines": [{"product_id": product_id, "quantity": 2}]}),
        ]

    async def create(self, **request: Any) -> Message:
        reply = await super().create(**request)
        if request["tools"][0]["name"] == "maj_qualification" and self.steps:
            name, arguments = self.steps.pop(0)
            block = reply.content[0]
            reply.content[0] = block.model_copy(
                update={"id": uuid4().hex, "name": name, "input": arguments}
            )
        return reply


async def test_the_sales_agent_prepares_a_quote_that_waits_for_validation(
    page: kit.Page,
    claude: kit.FakeClaude,
    whatsapp: list[tuple[Any, ...]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    await _write(page, "Bonjour")
    seller = Seller(await _product(page, **SITE))
    seller.answers = ["Le devis de 7 000 000 GNF sera envoyé après vérification."]
    monkeypatch.setattr(claude, "create", seller.create)
    await _write(page, "Faites-moi un devis pour deux sites")

    [quote] = (await page.client.get("/api/v1/quotes")).json()
    assert (quote["total_gnf"], quote["status"]) == (7_000_000, "pending_approval")
    results = str(seller.calls[-1]["messages"])
    assert '"unit_price_gnf": 3500000' in results
    assert (await _quote_request(page)).status == "pending"
    assert whatsapp == []


async def test_only_the_owner_changes_the_catalog(page: kit.Page, log_in_as: LogIn) -> None:
    product = await _product(page, **SITE)
    await log_in_as(page.tenant_id, "member")

    assert (await page.client.post(PRODUCTS, json=UPKEEP)).status_code == 403
    assert (await page.client.put(f"{PRODUCTS}/{product}", json=SITE)).status_code == 403
    assert (
        await page.client.post("/api/v1/catalog/import", content=b"nom;prix")
    ).status_code == 403
    response = await page.client.put("/api/v1/catalog/quote-settings", json={})
    assert response.status_code == 403
    assert len((await page.client.get(PRODUCTS)).json()) == 1


async def test_csv_import_updates_by_name_and_is_all_or_nothing(page: kit.Page) -> None:
    await _product(page, **SITE)

    async def send(content: bytes) -> httpx.Response:
        return await page.client.post("/api/v1/catalog/import", content=content)

    wrong = await send(b"nom;prix\nFormation;800000\nLogo;12,5\n")
    assert (wrong.status_code, wrong.json()["detail"]) == (400, "Ligne 3 : nom ou prix invalide.")
    assert len((await page.client.get(PRODUCTS)).json()) == 1

    header = "Nom;Unite;Prix;A_partir_de\n"
    rows = "Site web vitrine;forfait;4 000 000;oui\nIdentité visuelle;;1500000;\n"
    response = await send((header + rows).encode("cp1252"))

    assert response.json() == {"imported": 2}
    found = (await page.client.get(PRODUCTS)).json()
    assert [
        (one["name"], one["unit"], one["unit_price_gnf"], one["price_is_minimum"]) for one in found
    ] == [
        ("Identité visuelle", "forfait", 1_500_000, False),
        ("Site web vitrine", "forfait", 4_000_000, True),
    ]

    await send(b"nom;prix\nSite web vitrine;4500000\n")
    [_, site] = (await page.client.get(PRODUCTS)).json()
    assert (site["unit_price_gnf"], site["price_is_minimum"]) == (4_500_000, True)


async def test_a_quote_of_another_tenant_is_not_found(
    page: kit.Page, claude: kit.FakeClaude, tenants: tuple[Any, Any], log_in_as: LogIn
) -> None:
    site = await _product(page, **SITE)
    await _write(page, "Je veux un site")
    quote = await _quote(page, await _lead(page), (site, 1))

    await log_in_as(tenants[1])

    assert (await page.client.get(quote["pdf_url"])).status_code == 404
    assert (await page.client.get("/api/v1/quotes")).json() == []


@respx.mock
async def test_the_messenger_file_is_uploaded_with_the_message() -> None:
    answer = {"recipient_id": "psid", "message_id": "m-1"}
    route = respx.post(f"{kit.GRAPH}/p-1/messages").mock(
        return_value=httpx.Response(200, json=answer)
    )

    await Meta().send_file("p-1", "token", "psid", "D-1.pdf", PDF, "application/pdf")

    body = route.calls.last.request.content
    assert b'name="filedata"; filename="D-1.pdf"' in body
    assert b'"type": "file"' in body and PDF in body
