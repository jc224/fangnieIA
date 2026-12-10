"""A comment showing interest becomes a prospect; the private invitation is validated."""

from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import select, update

from app import worker
from app.core import approvals, replies
from app.db import tenant_session
from app.models import Lead, SocialInteraction
from tests.conftest import LogIn
from tests.integration import test_replies as kit

claude = kit.claude
facebook = kit.facebook
page = kit.page
readable_tokens = kit.readable_tokens
clean_pages = kit.clean_pages


async def _leads(page: kit.Page) -> list[dict[str, str]]:
    response = await page.client.get("/api/v1/leads")
    assert response.is_success
    return response.json()


async def test_a_price_question_creates_a_prospect_and_proposes_a_private_chat(
    page: kit.Page, claude: kit.FakeClaude, facebook: kit.Spy
) -> None:
    await page.receive(page.comment("C'est combien ?", "person-1", comment_id="c-1"))

    [lead] = await _leads(page)
    assert (lead["name"], lead["source"], lead["stage"]) == ("Mariama", "facebook", "new")
    assert lead["message"] == "C'est combien ?"
    [invitation] = await kit.requests(page.tenant_id, invitations=True)
    assert invitation.status == "pending"
    assert invitation.draft == replies.INVITATION
    await worker.execute_approval_task({}, page.tenant_id, invitation.id)
    await approvals.sweep()
    await kit.run_worker()
    assert facebook.sent == []

    assert await kit.approve(page, invitation) == "executed"
    await worker.execute_approval_task({}, page.tenant_id, invitation.id)

    assert facebook.sent == [("send_private_reply", "c-1", replies.INVITATION)]
    assert [one["stage"] for one in await _leads(page)] == ["contacted"]


async def test_a_person_is_a_prospect_and_is_invited_only_once(
    page: kit.Page, claude: kit.FakeClaude
) -> None:
    await page.receive(page.comment("C'est combien ?", "person-1"))
    async with tenant_session(page.tenant_id) as db:
        await db.execute(update(Lead).values(last_activity_at=datetime(2025, 1, 1, tzinfo=UTC)))

    await page.receive(page.comment("Une démo est possible ?", "person-1"))

    assert len(await _leads(page)) == 1
    assert len(await kit.requests(page.tenant_id, invitations=True)) == 1
    async with tenant_session(page.tenant_id) as db:
        lead = (await db.scalars(select(Lead))).one()
    assert lead.last_activity_at > datetime.now(UTC) - timedelta(minutes=1)


async def test_a_message_creates_a_prospect_without_a_second_invitation(
    page: kit.Page, claude: kit.FakeClaude
) -> None:
    await page.receive(page.message("Comment ça marche ?"))

    [lead] = await _leads(page)
    assert (lead["name"], lead["source"]) == (None, "messenger")
    assert await kit.requests(page.tenant_id, invitations=True) == []


async def test_no_prospect_without_a_clear_interest(page: kit.Page, claude: kit.FakeClaude) -> None:
    claude.classes = {
        "Merci": ("autre", "normal", 0.9),
        "Peut-être": ("vente", "normal", 0.4),
        "Remboursez-moi": ("reclamation", "high", 0.9),
    }
    await page.receive(*(page.comment(content) for content in [*claude.classes, "STOP"]))

    assert await _leads(page) == []
    assert await kit.requests(page.tenant_id, invitations=True) == []


async def test_invitation_is_not_sent_after_a_stop_or_too_late(
    page: kit.Page, claude: kit.FakeClaude, facebook: kit.Spy
) -> None:
    await page.receive(page.comment("C'est combien ?", "person-1"))
    await page.receive(page.comment("Vos prix ?", "person-2"))
    stopped, late = await kit.requests(page.tenant_id, invitations=True)
    await page.receive(page.comment("STOP", "person-1"))
    async with tenant_session(page.tenant_id) as db:
        await db.execute(
            update(SocialInteraction)
            .where(SocialInteraction.author_external_id == "person-2")
            .values(received_at=datetime.now(UTC) - timedelta(days=7))
        )

    assert await kit.approve(page, stopped) == "failed"
    assert await kit.approve(page, late) == "failed"

    assert facebook.sent == []


async def test_other_tenant_sees_no_prospect(
    page: kit.Page, claude: kit.FakeClaude, tenants: tuple[UUID, UUID], log_in_as: LogIn
) -> None:
    await page.receive(page.comment("C'est combien ?"))
    await log_in_as(tenants[1])

    assert await _leads(page) == []
