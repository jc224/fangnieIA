"""Tracking: figures match the stored data, and the chat can act on nothing outside."""

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any
from uuid import UUID, uuid4

import pytest
from anthropic.types import Message
from httpx import AsyncClient
from sqlalchemy import select

from app.agents.tools import chat_tools
from app.config import get_settings
from app.connectors.whatsapp import FakeWhatsApp
from app.core import llm, tasks
from app.db import tenant_session
from app.models import (
    ApprovalRequest,
    Contact,
    FollowUp,
    Invoice,
    Lead,
    Payment,
    Quote,
    SocialInteraction,
    Task,
    ToolCall,
)
from tests.conftest import LogIn


def _ago(days: int) -> datetime:
    return datetime.now(UTC) - timedelta(days=days)


def _message(tenant_id: UUID, author: str, days: int, intent: str) -> SocialInteraction:
    return SocialInteraction(
        tenant_id=tenant_id,
        kind="whatsapp",
        external_id=uuid4().hex,
        author_external_id=author,
        text="Bonjour",
        intent=intent,
        received_at=_ago(days),
    )


async def _prospect(
    tenant_id: UUID, author: str, stage: str, days: int = 1, messenger_id: str | None = None
) -> UUID:
    async with tenant_session(tenant_id) as db:
        contact = Contact(
            tenant_id=tenant_id,
            source="messenger",
            external_id=author,
            messenger_id=messenger_id,
            name=author,
        )
        db.add(contact)
        await db.flush()
        lead = Lead(tenant_id=tenant_id, contact_id=contact.id, stage=stage, created_at=_ago(days))
        db.add(lead)
        await db.flush()
    return lead.id


async def _payments(tenant_id: UUID) -> None:
    """Two paid on a quote, one still pending, and the subscription to Fangnie."""
    async with tenant_session(tenant_id) as db:
        quote = Quote(
            tenant_id=tenant_id,
            number="D-2026-0001",
            customer_name="Client",
            total_gnf=3_000_000,
            deposit_gnf=0,
            valid_until=_ago(-10).date(),
            pdf_path="devis",
        )
        invoice = Invoice(
            tenant_id=tenant_id, number="F-1", period_start=_ago(0).date(), amount_gnf=350_000
        )
        db.add_all([quote, invoice])
        await db.flush()
        for amount, status, paid_days_ago, target in (
            (1_000_000, "paid", 2, {"quote_id": quote.id}),
            (500_000, "paid", 45, {"quote_id": quote.id}),
            (700_000, "pending", None, {"quote_id": quote.id}),
            (350_000, "paid", 1, {"invoice_id": invoice.id}),
        ):
            db.add(
                Payment(
                    tenant_id=tenant_id,
                    amount_gnf=amount,
                    status=status,
                    paid_at=None if paid_days_ago is None else _ago(paid_days_ago),
                    expires_at=_ago(-1),
                    **target,
                )
            )


async def test_figures_match_the_stored_data(
    client: AsyncClient, tenants: tuple[UUID, UUID], log_in_as: LogIn
) -> None:
    tenant_id = tenants[0]
    await _prospect(tenant_id, "a", "won", messenger_id="a-private")
    await _prospect(tenant_id, "b", "new")
    await _prospect(tenant_id, "c", "qualified", days=60)
    await _payments(tenant_id)
    async with tenant_session(tenant_id) as db:
        db.add_all(
            [
                # The same person in comment and in private is one conversation.
                _message(tenant_id, "a", 1, "vente"),
                _message(tenant_id, "a-private", 2, "vente"),
                _message(tenant_id, "visitor", 3, "support"),
                _message(tenant_id, "old", 60, "support"),
            ]
        )
    await log_in_as(tenant_id)

    found = (await client.get("/api/v1/dashboard/kpis")).json()
    assert found == {
        "conversations": 2,
        "prospects": 2,
        "conversion_percent": 50,
        "revenue_gnf": 1_000_000,
        "intents": [
            {"intent": "vente", "count": 2, "percent": 67},
            {"intent": "support", "count": 1, "percent": 33},
        ],
    }
    quarter = (await client.get("/api/v1/dashboard/kpis?days=90")).json()
    assert (quarter["conversations"], quarter["prospects"]) == (3, 3)
    assert (quarter["conversion_percent"], quarter["revenue_gnf"]) == (33, 1_500_000)

    await log_in_as(tenants[1])
    other = (await client.get("/api/v1/dashboard/kpis")).json()
    assert (other["conversations"], other["prospects"], other["revenue_gnf"]) == (0, 0, 0)
    assert other["conversion_percent"] is None


async def test_figures_tasks_and_moves_are_for_the_owner(
    client: AsyncClient, tenants: tuple[UUID, UUID], log_in_as: LogIn
) -> None:
    await log_in_as(tenants[0], role="member")
    assert (await client.get("/api/v1/dashboard/kpis")).status_code == 403
    assert (await client.get("/api/v1/tasks")).status_code == 403
    move = await client.post(f"/api/v1/leads/{uuid4()}/move", json={"action": "next"})
    assert move.status_code == 403
    assert (await client.get("/api/v1/dashboard/activity")).json() == []


async def test_moving_a_prospect_and_closing_stops_follow_ups(
    client: AsyncClient, tenants: tuple[UUID, UUID], log_in_as: LogIn
) -> None:
    tenant_id = tenants[0]
    lead_id = await _prospect(tenant_id, "a", "negotiation")
    async with tenant_session(tenant_id) as db:
        message = _message(tenant_id, "a", 1, "vente")
        db.add(message)
        await db.flush()
        db.add(
            FollowUp(
                tenant_id=tenant_id,
                lead_id=lead_id,
                interaction_id=message.id,
                step="d1",
                due_at=_ago(-1),
            )
        )
    await log_in_as(tenant_id)
    url = f"/api/v1/leads/{lead_id}/move"

    assert (await client.post(url, json={"action": "next"})).status_code == 204
    assert (await client.post(url, json={"action": "next"})).status_code == 409
    async with tenant_session(tenant_id) as db:
        assert (await db.get_one(Lead, lead_id)).stage == "won"
        assert await db.scalar(select(FollowUp.status)) == "cancelled"
    assert (await client.post(url, json={"action": "reopen"})).status_code == 204
    assert (await client.post(url, json={"action": "lose"})).status_code == 204
    [lead] = (await client.get("/api/v1/leads")).json()
    assert lead["stage"] == "lost"
    [latest, *_] = (await client.get("/api/v1/dashboard/activity")).json()
    assert latest["type"] == "lead.stage_changed"

    await log_in_as(tenants[1])
    assert (await client.post(url, json={"action": "reopen"})).status_code == 404


async def test_tasks_are_listed_completed_and_reminded_once(
    client: AsyncClient,
    tenants: tuple[UUID, UUID],
    log_in_as: LogIn,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sent: list[str] = []

    async def send_text(self: FakeWhatsApp, phone: str, text: str) -> None:
        sent.append(text)

    monkeypatch.setattr(FakeWhatsApp, "send_text", send_text)
    await log_in_as(tenants[0])
    await client.post("/api/v1/tasks", json={"title": "Plus tard"})
    due = await client.post(
        "/api/v1/tasks", json={"title": "Appeler Fanta", "due_at": "2026-01-01T09:00"}
    )
    assert due.json()["due_at"] == "2026-01-01T09:00:00Z"
    assert (await client.post("/api/v1/tasks", json={"title": "  "})).status_code == 422

    await tasks.remind_due()
    await tasks.remind_due()
    [reminder] = sent
    assert "1 tâche(s)" in reminder

    task_url = f"/api/v1/tasks/{due.json()['id']}/done"
    assert (await client.post(task_url)).status_code == 204
    listed = (await client.get("/api/v1/tasks")).json()
    assert [(one["title"], one["done_at"] is None) for one in listed] == [
        ("Plus tard", True),
        ("Appeler Fanta", False),
    ]
    await log_in_as(tenants[1])
    assert (await client.post(task_url)).status_code == 404
    assert (await client.get("/api/v1/tasks")).json() == []


class FakeClaude:
    """Calls the prepared tools in turn."""

    def __init__(self) -> None:
        self.script: list[tuple[str, dict[str, Any]]] = []
        self.offered: list[str] = []

    async def create(self, **request: Any) -> Message:
        self.offered = [tool["name"] for tool in request["tools"]]
        name, arguments = self.script.pop(0)
        block = {"type": "tool_use", "id": uuid4().hex, "name": name, "input": arguments}
        reply = Message.model_validate(
            {
                "id": "msg_test",
                "type": "message",
                "role": "assistant",
                "model": "claude-haiku-5-5",
                "stop_reason": "tool_use",
                "content": [block],
                "usage": {"input_tokens": 10, "output_tokens": 10},
            }
        )
        reply._request_id = "req_test"
        return reply


@pytest.fixture
def claude(monkeypatch: pytest.MonkeyPatch, redis_database: None) -> Iterator[FakeClaude]:
    fake = FakeClaude()
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    monkeypatch.setattr(llm, "get_client", lambda api_key: SimpleNamespace(messages=fake))
    get_settings.cache_clear()
    yield fake
    monkeypatch.undo()
    get_settings.cache_clear()


def _answer(text: str) -> tuple[str, dict[str, Any]]:
    return "repondre", {"agent": "sales", "urgent": False, "text": text}


ASK = {"messages": [{"role": "user", "text": "Envoie un devis et note de rappeler Fanta"}]}


async def test_chat_notes_a_task_but_sends_nothing(
    client: AsyncClient, tenants: tuple[UUID, UUID], log_in_as: LogIn, claude: FakeClaude
) -> None:
    await log_in_as(tenants[0])
    claude.script = [
        ("lister_prospects", {}),
        ("creer_tache", {"title": "Rappeler Fanta", "due_at": None}),
        _answer("Il en coûte 9 000 000 GNF."),
        _answer("Tâche notée. Le devis se prépare dans Vente."),
    ]

    reply = await client.post("/api/v1/chat", json=ASK)

    assert reply.json() == {
        "agent": "sales",
        "urgent": False,
        "text": "Tâche notée. Le devis se prépare dans Vente.",
    }
    async with tenant_session(tenants[0]) as db:
        assert await db.scalar(select(Task.created_by)) == "agent"
        assert (await db.scalars(select(ApprovalRequest))).all() == []
        refused = select(ToolCall.error).where(
            ToolCall.name == "repondre", ToolCall.error.is_not(None)
        )
        assert "montant" in str(await db.scalar(refused))


async def test_chat_of_a_member_only_reads_prospects(
    client: AsyncClient, tenants: tuple[UUID, UUID], log_in_as: LogIn, claude: FakeClaude
) -> None:
    await log_in_as(tenants[0], role="member")
    claude.script = [_answer("Bonjour.")]
    assert (await client.post("/api/v1/chat", json=ASK)).is_success
    assert claude.offered == ["repondre", "lister_prospects"]


def test_no_tool_of_the_chat_is_sensitive() -> None:
    offered = [
        chat_tools.consulter_indicateurs(uuid4(), set()),
        chat_tools.lister_prospects(uuid4(), set()),
        chat_tools.creer_tache(uuid4()),
        chat_tools.repondre(set(), []),
    ]
    assert all(one.risk != "sensitive" for one in offered)
