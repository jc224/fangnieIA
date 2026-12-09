from collections.abc import Iterator
from decimal import Decimal
from types import SimpleNamespace
from typing import Any
from uuid import UUID

import anthropic
import httpx2
import pytest
from anthropic.types import Message
from sqlalchemy import select

from app.config import get_settings
from app.core import costs, llm
from app.core.errors import BudgetExceeded, LlmRefused, LlmUnavailable
from app.db import tenant_session
from app.models import Event, LlmCall, UsageCost

HAIKU, SONNET = "claude-haiku-5-5", "claude-sonnet-5-5"
UNAVAILABLE = anthropic.APIConnectionError(request=httpx2.Request("POST", "http://test"))


def reply(stop_reason: str = "end_turn", input_tokens: int = 1000) -> Message:
    message = Message.model_validate(
        {
            "id": "msg_test",
            "type": "message",
            "role": "assistant",
            "model": HAIKU,
            "stop_reason": stop_reason,
            "content": [{"type": "text", "text": "Bonjour"}],
            "usage": {"input_tokens": input_tokens, "output_tokens": 200},
        }
    )
    message._request_id = "req_test"
    return message


class FakeClaude:
    def __init__(self) -> None:
        self.outcomes: list[Message | Exception] = []
        self.calls: list[dict[str, Any]] = []

    async def create(self, **request: Any) -> Message:
        self.calls.append(request)
        outcome = self.outcomes.pop(0) if self.outcomes else reply()
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


@pytest.fixture
def claude(monkeypatch: pytest.MonkeyPatch, redis_database: None) -> Iterator[FakeClaude]:
    fake = FakeClaude()
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    monkeypatch.setattr(llm, "get_client", lambda api_key: SimpleNamespace(messages=fake))
    get_settings.cache_clear()
    yield fake
    monkeypatch.undo()
    get_settings.cache_clear()


async def ask(tenant_id: UUID, *, writer: bool = False) -> str:
    return await llm.complete(
        tenant_id,
        agent="sales",
        purpose="test",
        system="Prompt figé",
        messages=[{"role": "user", "content": "Bonjour"}],
        writer=writer,
    )


async def spend(tenant_id: UUID, amount: str) -> None:
    async with tenant_session(tenant_id) as db:
        await costs.add_usage(db, tenant_id, "sales", HAIKU, Decimal(amount))


async def test_call_is_journalled_with_its_cost(
    tenants: tuple[UUID, UUID], claude: FakeClaude
) -> None:
    assert await ask(tenants[0]) == "Bonjour"
    await ask(tenants[0])

    async with tenant_session(tenants[0]) as db:
        calls = (await db.scalars(select(LlmCall))).all()
        total = await db.scalar(select(UsageCost))
    assert [(c.model, c.cost_usd, c.request_id) for c in calls] == [
        (HAIKU, Decimal("0.000200"), "req_test")
    ] * 2
    assert total is not None and (total.calls, total.cost_usd) == (2, Decimal("0.000400"))
    assert claude.calls[0]["system"][0]["cache_control"] == {"type": "ephemeral"}


async def test_at_full_budget_the_writer_is_replaced_by_haiku(
    tenants: tuple[UUID, UUID], claude: FakeClaude
) -> None:
    await ask(tenants[0], writer=True)
    await spend(tenants[0], "5")
    await ask(tenants[0], writer=True)

    assert [call["model"] for call in claude.calls] == [SONNET, HAIKU]


async def test_at_120_percent_no_call_is_made(
    tenants: tuple[UUID, UUID], claude: FakeClaude
) -> None:
    await spend(tenants[0], "6")

    with pytest.raises(BudgetExceeded):
        await ask(tenants[0])
    assert claude.calls == []
    await ask(tenants[1])


async def test_alert_is_recorded_once_when_80_percent_is_crossed(
    tenants: tuple[UUID, UUID], claude: FakeClaude
) -> None:
    await spend(tenants[0], "3.9999")
    await ask(tenants[0])
    await ask(tenants[0])

    async with tenant_session(tenants[0]) as db:
        alerts = (await db.scalars(select(Event.type))).all()
    assert alerts == ["budget.alert"]


async def test_the_other_model_takes_over_then_gives_up(
    tenants: tuple[UUID, UUID], claude: FakeClaude
) -> None:
    claude.outcomes = [UNAVAILABLE, reply()]
    assert await ask(tenants[0]) == "Bonjour"
    claude.outcomes = [UNAVAILABLE, UNAVAILABLE]
    with pytest.raises(LlmUnavailable):
        await ask(tenants[0])

    assert [call["model"] for call in claude.calls] == [HAIKU, SONNET] * 2


async def test_refusal_is_billed_then_raised(
    tenants: tuple[UUID, UUID], claude: FakeClaude
) -> None:
    claude.outcomes = [reply("refusal")]

    with pytest.raises(LlmRefused):
        await ask(tenants[0])
    async with tenant_session(tenants[0]) as db:
        assert len((await db.scalars(select(LlmCall))).all()) == 1
