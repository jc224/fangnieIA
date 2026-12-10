"""Follow-ups: validated one by one, within the messaging rules, stopped by any answer."""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select, update

from app import worker
from app.connectors.whatsapp import FakeWhatsApp
from app.core import approvals, followup_sending, replies
from app.db import tenant_session
from app.models import ApprovalRequest, FollowUp, SocialInteraction
from tests.integration import test_replies as kit
from tests.integration import test_sales as sales_kit

claude = kit.claude
facebook = kit.facebook
page = kit.page
readable_tokens = kit.readable_tokens
clean_pages = kit.clean_pages
whatsapp = sales_kit.whatsapp

PHONE = sales_kit.PHONE


@pytest.fixture
def templates(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, str]]:
    sent: list[tuple[str, str]] = []

    async def send_template(self: FakeWhatsApp, phone: str, name: str) -> None:
        sent.append((phone, name))

    monkeypatch.setattr(FakeWhatsApp, "send_template", send_template)
    return sent


async def _answered(page: kit.Page) -> None:
    """A prospect writes on WhatsApp and receives the validated answer."""
    await sales_kit._write_on_whatsapp(page, "C'est combien ?")
    assert await kit.approve(page, await sales_kit._pending(page)) == "executed"


async def _follow_ups(page: kit.Page) -> list[FollowUp]:
    async with tenant_session(page.tenant_id) as db:
        return list(await db.scalars(select(FollowUp).order_by(FollowUp.step)))


async def _statuses(page: kit.Page) -> list[str]:
    return [one.status for one in await _follow_ups(page)]


async def _make_due(page: kit.Page, step: str, *, window_closed: bool = False) -> None:
    async with tenant_session(page.tenant_id) as db:
        due = datetime.now(UTC) - timedelta(minutes=1)
        await db.execute(update(FollowUp).where(FollowUp.step == step).values(due_at=due))
        if window_closed:
            earlier = SocialInteraction.received_at - timedelta(days=3)
            await db.execute(update(SocialInteraction).values(received_at=earlier))
    await worker.prepare_follow_ups_task({})
    await kit.run_worker()


async def _request(page: kit.Page) -> ApprovalRequest:
    [request] = [
        one
        for one in await kit.requests(page.tenant_id)
        if one.action_type == followup_sending.SEND_FOLLOW_UP
    ]
    return request


async def test_a_prospect_is_followed_up_once_validated(
    page: kit.Page, claude: kit.FakeClaude, whatsapp: list[tuple[str, str]]
) -> None:
    await _answered(page)
    planned = await _follow_ups(page)
    assert [(one.step, one.status) for one in planned] == [
        ("d1", "planned"),
        ("d3", "planned"),
        ("d7", "planned"),
    ]
    delays = [one.due_at - datetime.now(UTC) for one in planned]
    assert timedelta(hours=19) < delays[0] <= timedelta(days=1)
    assert timedelta(days=6) < delays[2] <= timedelta(days=7)
    await worker.prepare_follow_ups_task({})
    assert await _statuses(page) == ["planned"] * 3

    await _make_due(page, "d1")
    request = await _request(page)
    await worker.execute_approval_task({}, page.tenant_id, request.id)
    assert len(whatsapp) == 1

    assert await kit.approve(page, request, "Bonjour, des nouvelles ?") == "executed"
    assert whatsapp[-1] == (PHONE, "Bonjour, des nouvelles ?")
    assert await _statuses(page) == ["sent", "planned", "planned"]
    [lead] = await sales_kit._leads(page)
    assert [one["status"] for one in lead["follow_ups"]] == ["sent", "planned", "planned"]


@pytest.mark.parametrize("answer", ["Oui, je suis intéressé", "STOP"])
async def test_an_answer_cancels_the_following_follow_ups(
    page: kit.Page, claude: kit.FakeClaude, whatsapp: list[tuple[str, str]], answer: str
) -> None:
    await _answered(page)
    await _make_due(page, "d1")
    request = await _request(page)

    await sales_kit._write_on_whatsapp(page, answer)

    assert await _statuses(page) == ["cancelled"] * 3
    stored = await approvals.get_request(page.tenant_id, request.id)
    assert stored.status == "expired"
    response = await page.client.post(f"/api/v1/approvals/{request.id}/approve", json={})
    assert response.status_code == 409
    await _make_due(page, "d3")
    assert len(whatsapp) == 1


async def test_a_follow_up_approved_before_the_answer_arrives_is_not_sent(
    page: kit.Page, claude: kit.FakeClaude, whatsapp: list[tuple[str, str]]
) -> None:
    await _answered(page)
    await _make_due(page, "d1")
    request = await _request(page)
    response = await page.client.post(f"/api/v1/approvals/{request.id}/approve", json={})
    assert response.is_success

    await sales_kit._write_on_whatsapp(page, "STOP")

    stored = await approvals.get_request(page.tenant_id, request.id)
    assert (stored.status, len(whatsapp)) == ("failed", 1)
    assert await _statuses(page) == ["cancelled"] * 3


async def test_outside_the_window_only_the_approved_template_leaves(
    page: kit.Page,
    claude: kit.FakeClaude,
    whatsapp: list[tuple[str, str]],
    templates: list[tuple[str, str]],
) -> None:
    await _answered(page)
    await _make_due(page, "d3", window_closed=True)
    request = await _request(page)
    [shown] = (await page.client.get("/api/v1/approvals")).json()
    assert shown["editable"] is False

    url = f"/api/v1/approvals/{request.id}"
    assert (await page.client.patch(url, json={"text": "Autre"})).status_code == 409
    response = await page.client.post(f"{url}/approve", json={"text": "Autre"})
    assert response.status_code == 409
    assert templates == []

    assert await kit.approve(page, request) == "executed"
    assert templates == [(PHONE, "fangnie_relance_d3")]
    assert len(whatsapp) == 1


async def test_a_refused_follow_up_is_not_sent_and_the_next_ones_remain(
    page: kit.Page, claude: kit.FakeClaude, whatsapp: list[tuple[str, str]]
) -> None:
    await _answered(page)
    await _make_due(page, "d1")
    request = await _request(page)

    assert (await page.client.post(f"/api/v1/approvals/{request.id}/reject")).is_success

    assert await _statuses(page) == ["cancelled", "planned", "planned"]
    assert len(whatsapp) == 1


async def test_after_a_pause_only_the_latest_due_step_is_proposed(
    page: kit.Page, claude: kit.FakeClaude, whatsapp: list[tuple[str, str]]
) -> None:
    await _answered(page)
    async with tenant_session(page.tenant_id) as db:
        past = FollowUp.due_at - timedelta(days=8)
        await db.execute(update(FollowUp).values(due_at=past))

    await worker.prepare_follow_ups_task({})

    assert await _statuses(page) == ["cancelled", "cancelled", "pending_approval"]


async def test_messenger_has_one_follow_up_within_its_window_only(
    page: kit.Page, claude: kit.FakeClaude, facebook: kit.Spy
) -> None:
    await page.receive(page.message("C'est combien ?", "person-1"))
    assert await kit.approve(page, await sales_kit._pending(page)) == "executed"
    assert [one.step for one in await _follow_ups(page)] == ["d1"]

    await _make_due(page, "d1", window_closed=True)

    assert await _statuses(page) == ["cancelled"]
    assert [one[0] for one in facebook.sent] == ["reply_message"]


async def test_a_messenger_follow_up_expires_with_the_window(
    page: kit.Page, claude: kit.FakeClaude, facebook: kit.Spy
) -> None:
    await page.receive(page.message("C'est combien ?", "person-1"))
    assert await kit.approve(page, await sales_kit._pending(page)) == "executed"
    await _make_due(page, "d1")
    request = await _request(page)
    assert request.expires_at < datetime.now(UTC) + replies.MESSAGING_WINDOW

    assert await kit.approve(page, request) == "executed"
    assert [one[0] for one in facebook.sent] == ["reply_message"] * 2
