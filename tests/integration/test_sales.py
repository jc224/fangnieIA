"""Qualification by conversation: nothing reaches a prospect without an approval."""

from typing import Any

import httpx
import pytest
import respx

from app import worker
from app.connectors.meta import FakeMeta, Meta
from app.connectors.whatsapp import FakeWhatsApp
from app.core import approvals, inbound, replies
from tests.integration import test_replies as kit

claude = kit.claude
facebook = kit.facebook
page = kit.page
readable_tokens = kit.readable_tokens
clean_pages = kit.clean_pages

PHONE = "+224620000099"


@pytest.fixture
def psid(monkeypatch: pytest.MonkeyPatch, facebook: kit.Spy) -> str:
    """Facebook gives the private identifier of a commenter when they are invited."""

    async def send_private_reply(
        self: FakeMeta, page_id: str, token: str, comment: str, message: str
    ) -> str:
        facebook.sent.append(("send_private_reply", comment, message))
        return "psid-1"

    monkeypatch.setattr(FakeMeta, "send_private_reply", send_private_reply)
    return "psid-1"


@pytest.fixture
def whatsapp(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, str]]:
    sent: list[tuple[str, str]] = []

    async def send_message(self: FakeWhatsApp, phone: str, text: str) -> None:
        sent.append((phone, text))

    monkeypatch.setattr(FakeWhatsApp, "send_message", send_message)
    return sent


async def _leads(page: kit.Page) -> list[dict[str, Any]]:
    response = await page.client.get("/api/v1/leads")
    assert response.is_success
    return response.json()


async def _write_on_whatsapp(page: kit.Page, text: str) -> None:
    await inbound.receive_whatsapp(page.tenant_id, PHONE, "Fanta", text)
    await kit.run_worker()


async def _pending(page: kit.Page) -> approvals.ApprovalRequest:
    """The only private answer waiting for validation."""
    [request] = [
        one
        for one in await kit.requests(page.tenant_id)
        if one.status == "pending" and one.action_type == replies.REPLY_MESSAGE
    ]
    return request


async def test_a_commenter_is_qualified_by_conversation(
    page: kit.Page, claude: kit.FakeClaude, facebook: kit.Spy, psid: str
) -> None:
    await page.receive(page.comment("C'est combien ?", "person-1", comment_id="c-1"))
    [comment_reply] = await kit.requests(page.tenant_id)
    assert comment_reply.agent == "social"
    [invitation] = await kit.requests(page.tenant_id, invitations=True)
    assert await kit.approve(page, invitation) == "executed"

    turns = [
        ("Je veux un site pour ma boutique", {"need": "Site pour une boutique"}),
        ("Environ 2 millions", {"budget_gnf": 2_000_000}),
        ("Ce mois-ci, et c'est moi qui décide", {"timeline": "now", "decision_maker": True}),
    ]
    for text, found in turns:
        claude.sheet = found
        await page.receive(page.message(text, psid))
        request = await _pending(page)
        assert (request.agent, request.action_type) == ("sales", replies.REPLY_MESSAGE)
        await worker.execute_approval_task({}, page.tenant_id, request.id)
        assert len([one for one in facebook.sent if one[0] == "reply_message"]) < len(turns)
        assert await kit.approve(page, request) == "executed"

    [lead] = await _leads(page)
    assert (lead["name"], lead["source"], lead["stage"]) == ("Mariama", "facebook", "qualified")
    sheet = (lead["need"], lead["budget_gnf"], lead["timeline"], lead["decision_maker"])
    assert sheet == ("Site pour une boutique", 2_000_000, "now", True)
    assert (lead["score"], lead["temperature"]) == (80, "hot")
    assert [one[0] for one in facebook.sent] == ["send_private_reply"] + ["reply_message"] * 3
    last_prompt = claude.calls[-1]["messages"][0]["content"]
    assert "Environ 2 millions" in last_prompt and "C'est combien ?" in last_prompt


async def test_nothing_is_sent_on_whatsapp_without_approval(
    page: kit.Page, claude: kit.FakeClaude, whatsapp: list[tuple[str, str]]
) -> None:
    claude.sheet = {"need": "Application de commande"}
    await _write_on_whatsapp(page, "Je veux une application")

    request = await _pending(page)
    assert (request.agent, request.target_label) == ("sales", "WhatsApp : message privé")
    await worker.execute_approval_task({}, page.tenant_id, request.id)
    await approvals.sweep()
    await kit.run_worker()
    assert whatsapp == []

    assert await kit.approve(page, request) == "executed"
    assert whatsapp == [(PHONE, f"{replies.WELCOME}\n\n{kit.ANSWER}")]
    [lead] = await _leads(page)
    assert (lead["source"], lead["stage"], lead["need"]) == (
        "whatsapp",
        "contacted",
        "Application de commande",
    )


async def test_a_refused_or_stopped_whatsapp_answer_is_never_sent(
    page: kit.Page, claude: kit.FakeClaude, whatsapp: list[tuple[str, str]]
) -> None:
    await _write_on_whatsapp(page, "C'est combien ?")
    refused = await _pending(page)
    response = await page.client.post(f"/api/v1/approvals/{refused.id}/reject")
    assert response.is_success
    await _write_on_whatsapp(page, "Et pour deux boutiques ?")
    stopped = await _pending(page)
    await _write_on_whatsapp(page, "STOP")

    assert await kit.approve(page, stopped) == "failed"
    assert whatsapp == []


async def test_a_project_to_describe_is_a_prospect_for_the_sales_agent(
    page: kit.Page, claude: kit.FakeClaude
) -> None:
    text = "Je voudrais une application pour mon restaurant"
    claude.classes = {text: ("cahier_des_charges", "normal", 0.9)}
    await _write_on_whatsapp(page, text)

    assert (await _pending(page)).agent == "sales"
    assert [one["source"] for one in await _leads(page)] == ["whatsapp"]


async def test_unknown_values_and_invented_amounts_are_not_recorded(
    page: kit.Page, claude: kit.FakeClaude
) -> None:
    claude.sheet = {"budget_gnf": 500_000}
    await _write_on_whatsapp(page, "J'ai 500 000")
    claude.sheet = {}
    claude.answers = ["Le site coûte 900 000 GNF.", kit.ANSWER]
    await _write_on_whatsapp(page, "Vous livrez quand ?")

    [lead] = await _leads(page)
    assert (lead["budget_gnf"], lead["need"]) == (500_000, None)
    drafts = [one.draft for one in await kit.requests(page.tenant_id)]
    assert not any("900 000" in draft for draft in drafts)


async def test_a_prospect_seen_in_private_first_is_merged_with_the_commenter(
    page: kit.Page, claude: kit.FakeClaude, psid: str
) -> None:
    await page.receive(page.comment("C'est combien ?", "person-1"))
    claude.sheet = {"need": "Site vitrine"}
    await page.receive(page.message("Je veux un site", psid))
    assert len(await _leads(page)) == 2

    [invitation] = await kit.requests(page.tenant_id, invitations=True)
    assert await kit.approve(page, invitation) == "executed"

    [lead] = await _leads(page)
    assert (lead["source"], lead["need"]) == ("facebook", "Site vitrine")
    assert lead["factors"][0] == {"key": "interactions", "points": 0.7}


@respx.mock
async def test_a_private_reply_returns_the_private_identifier_of_the_person() -> None:
    answer = {"recipient_id": "psid-9", "message_id": "m-1"}
    respx.post(f"{kit.GRAPH}/p-1/messages").mock(return_value=httpx.Response(200, json=answer))

    assert await Meta().send_private_reply("p-1", "token", "c-1", "Bonjour") == "psid-9"
