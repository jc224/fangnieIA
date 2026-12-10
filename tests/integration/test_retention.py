"""Messages and prospects are erased once their retention is over, tenant by tenant."""

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from sqlalchemy import select

from app import worker
from app.core import approvals, retention
from app.db import tenant_session
from app.models import (
    AgentRun,
    ApprovalRequest,
    Contact,
    Event,
    Lead,
    SocialAccount,
    SocialInteraction,
    ToolCall,
)
from tests.integration.test_meta_webhooks import add_page

SECRET = "Je m'appelle Mariama"


async def _page(tenant_id: UUID) -> UUID:
    await add_page(tenant_id)
    async with tenant_session(tenant_id) as db:
        return (await db.scalars(select(SocialAccount.id))).one()


async def _conversation(
    tenant_id: UUID, account_id: UUID, age: int, reason: str | None = None
) -> tuple[UUID, UUID]:
    """An interaction, its validated answer and the journal of the proposal."""
    when = datetime.now(UTC) - timedelta(days=age)
    async with tenant_session(tenant_id) as db:
        item = SocialInteraction(
            tenant_id=tenant_id,
            account_id=account_id,
            kind="message",
            external_id=uuid4().hex,
            author_external_id="person-1",
            author_name="Mariama",
            text=SECRET,
            reply_draft=SECRET,
            escalation_reason=reason,
            received_at=when,
        )
        run = AgentRun(tenant_id=tenant_id, agent="social", trigger="test", status="done")
        db.add_all([item, run])
        await db.flush()
        db.add(
            ToolCall(
                tenant_id=tenant_id,
                agent_run_id=run.id,
                name="proposer_reponse",
                args={"text": SECRET},
                risk="write",
                created_at=when,
            )
        )
        approval_id = await approvals.add_request(
            db,
            tenant_id,
            agent="social",
            action_type="reply_message",
            target_label="Page : message privé",
            draft=SECRET,
            params={"interaction_id": str(item.id)},
        )
        request = await db.get_one(ApprovalRequest, approval_id)
        request.final, request.status = SECRET, "executed"
    return item.id, approval_id


async def _prospect(tenant_id: UUID, source_id: UUID, age: int, silent: int) -> UUID:
    """A prospect created `age` days ago, who last wrote `silent` days ago."""
    now = datetime.now(UTC)
    async with tenant_session(tenant_id) as db:
        contact = Contact(
            tenant_id=tenant_id,
            name="Mariama",
            source="messenger",
            external_id=uuid4().hex,
            created_at=now - timedelta(days=age),
        )
        db.add(contact)
        await db.flush()
        db.add(
            Lead(
                tenant_id=tenant_id,
                contact_id=contact.id,
                source_interaction_id=source_id,
                last_activity_at=now - timedelta(days=silent),
            )
        )
    return contact.id


async def _copies(tenant_id: UUID, approval_id: UUID) -> tuple[str, str | None]:
    request = await approvals.get_request(tenant_id, approval_id)
    return request.draft, request.final


@pytest.mark.usefixtures("redis_database")
async def test_only_expired_personal_data_is_erased(tenants: tuple[UUID, UUID]) -> None:
    pages = {tenant: await _page(tenant) for tenant in tenants}
    first, second = tenants
    old_id, old_approval = await _conversation(first, pages[first], 800)
    recent_id, recent_approval = await _conversation(first, pages[first], 700)
    stop_id, _ = await _conversation(first, pages[first], 800, "opt_out")
    other_id, other_approval = await _conversation(second, pages[second], 800)

    gone = await _prospect(first, old_id, 800, 800)
    active = await _prospect(first, old_id, 800, 10)

    await worker.purge_expired_conversations_task({})
    await retention.purge_expired_conversations()

    async with tenant_session(first) as db:
        assert await db.get(SocialInteraction, old_id) is None
        assert (await db.get_one(SocialInteraction, recent_id)).text == SECRET
        stop = await db.get_one(SocialInteraction, stop_id)
        assert (stop.text, stop.author_name, stop.reply_draft) == ("", None, None)
        assert stop.author_external_id == "person-1"
        args = (await db.scalars(select(ToolCall.args).order_by(ToolCall.created_at))).all()
        assert args == [{}, {}, {"text": SECRET}]
        purged = select(Event.payload).where(Event.type == "retention.purged")
        assert (await db.scalars(purged)).all() == [{"interactions": 2, "prospects": 1}]
        assert await db.get(Contact, gone) is None
        # The prospect still writing is kept; its erased first message is no longer linked.
        [lead] = await db.scalars(select(Lead))
        assert (lead.contact_id, lead.source_interaction_id) == (active, None)
    assert await _copies(first, old_approval) == (retention.ERASED, None)
    assert await _copies(first, recent_approval) == (SECRET, SECRET)
    assert await _copies(second, other_approval) == (retention.ERASED, None)
    async with tenant_session(second) as db:
        assert await db.get(SocialInteraction, other_id) is None
