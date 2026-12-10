import json
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any
from uuid import UUID

import pytest
from anthropic.types import Message
from httpx import AsyncClient
from sqlalchemy import select

from app import worker
from app.agents.base import MAX_TOOL_CALLS
from app.config import get_settings
from app.core import llm, social_content
from app.db import tenant_session
from app.models import AgentRun, ApprovalRequest, Event, LlmCall, SocialPost, ToolCall
from app.schemas.social import BusinessProfile
from tests.conftest import LogIn

HAIKU, SONNET = "claude-haiku-5-5", "claude-sonnet-5-5"
PROFILE = BusinessProfile(activity="Agence digitale", offer="Abonnement Pro à 350 000 GNF")


def publication(text: str = "Texte") -> dict[str, Any]:
    return {
        "format": "text",
        "text": text,
        "text_soussou": "Texte soussou",
        "hashtags": ["#Guinée"],
        "call_to_action": "Écrivez-nous",
        "media_idea": "Photo de la boutique",
    }


def calendar(count: int = 8, text: str = "Texte") -> dict[str, Any]:
    start = datetime.now(UTC).date() + timedelta(days=1)
    return {
        "publications": [
            publication(text)
            | {
                "platform": "facebook" if index < 5 else "tiktok",
                "theme": "Astuce",
                "day": (start + timedelta(days=index % 7)).isoformat(),
                "hour": "18:00",
            }
            for index in range(count)
        ]
    }


def tool_reply(name: str, arguments: dict[str, Any]) -> Message:
    return Message.model_validate(
        {
            "id": "msg_test",
            "type": "message",
            "role": "assistant",
            "model": HAIKU,
            "stop_reason": "tool_use",
            "content": [{"type": "tool_use", "id": "toolu_1", "name": name, "input": arguments}],
            "usage": {"input_tokens": 1000, "output_tokens": 5000},
        }
    )


class FakeClaude:
    """Answers every call with the next prepared reply, repeating the last one."""

    def __init__(self) -> None:
        self.replies: list[Message] = []
        self.calls: list[dict[str, Any]] = []

    async def create(self, **request: Any) -> Message:
        self.calls.append(json.loads(json.dumps(request, default=str)))
        reply = self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]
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


@pytest.fixture
async def owner(
    client: AsyncClient, tenants: tuple[UUID, UUID], log_in_as: LogIn
) -> tuple[UUID, UUID]:
    await log_in_as(tenants[0])
    await social_content.save_profile(tenants[0], PROFILE)
    return tenants


async def rows(tenant_id: UUID, model: type[Any]) -> list[Any]:
    async with tenant_session(tenant_id) as db:
        return list(await db.scalars(select(model)))


async def test_week_of_eight_drafts_with_traced_cost(
    client: AsyncClient, owner: tuple[UUID, UUID], claude: FakeClaude
) -> None:
    claude.replies = [tool_reply("proposer_calendrier", calendar())]

    response = await client.post("/api/v1/social/calendar")

    assert response.status_code == 200
    assert len(response.json()) == 8
    assert {post["status"] for post in response.json()} == {"draft"}
    assert len((await client.get("/api/v1/social/posts")).json()) == 8
    request = claude.calls[0]
    assert request["model"] == HAIKU
    assert request["tools"][0]["strict"] is True
    assert request["tools"][0]["input_schema"]["additionalProperties"] is False
    [run] = await rows(owner[0], AgentRun)
    [call] = await rows(owner[0], LlmCall)
    assert (run.status, run.tool_calls_count) == ("done", 1)
    assert call.agent_run_id == run.id
    assert 0 < call.cost_usd < 0.05
    # Drafts only: nothing sensitive is requested, let alone sent.
    assert await rows(owner[0], ApprovalRequest) == []
    assert await rows(owner[1], SocialPost) == []


async def test_week_is_not_generated_twice(
    client: AsyncClient, owner: tuple[UUID, UUID], claude: FakeClaude
) -> None:
    claude.replies = [tool_reply("proposer_calendrier", calendar())]
    await client.post("/api/v1/social/calendar")

    response = await client.post("/api/v1/social/calendar")

    assert response.status_code == 409
    assert len(claude.calls) == 1


async def test_rejected_arguments_are_sent_back_to_the_model(
    client: AsyncClient, owner: tuple[UUID, UUID], claude: FakeClaude
) -> None:
    claude.replies = [
        tool_reply("proposer_calendrier", calendar(count=3)),
        tool_reply("proposer_calendrier", calendar(text="Seulement 99 000 GNF")),
        tool_reply("proposer_calendrier", calendar(text="Seulement 350 000 GNF")),
    ]

    response = await client.post("/api/v1/social/calendar")

    assert response.status_code == 200
    result = claude.calls[2]["messages"][-1]["content"][0]
    assert result["is_error"] is True
    assert "99000" in result["content"]
    errors = [call.error for call in await rows(owner[0], ToolCall)]
    assert sum(error is not None for error in errors) == 2


async def test_task_goes_to_a_human_after_eight_tool_calls(
    client: AsyncClient, owner: tuple[UUID, UUID], claude: FakeClaude
) -> None:
    claude.replies = [tool_reply("proposer_calendrier", calendar(count=1))]

    response = await client.post("/api/v1/social/calendar")

    assert response.status_code == 502
    assert len(claude.calls) == MAX_TOOL_CALLS == 8
    [run] = await rows(owner[0], AgentRun)
    assert run.status == "handed_off"
    assert "agent.handed_off" in {event.type for event in await rows(owner[0], Event)}
    assert await rows(owner[0], SocialPost) == []


@pytest.mark.parametrize(("careful", "model"), [(False, HAIKU), (True, SONNET)])
async def test_single_publication_uses_the_writer_only_on_request(
    client: AsyncClient,
    owner: tuple[UUID, UUID],
    claude: FakeClaude,
    careful: bool,
    model: str,
) -> None:
    claude.replies = [tool_reply("rediger_publication", publication())]
    when = (datetime.now(UTC) + timedelta(days=2)).isoformat()
    body = {"platform": "tiktok", "theme": "Astuce", "tone": "Chaleureux", "scheduled_at": when}

    response = await client.post("/api/v1/social/posts", json=body | {"careful": careful})

    assert response.status_code == 200
    assert response.json()["platform"] == "tiktok"
    assert claude.calls[0]["model"] == model
    assert await rows(owner[0], ApprovalRequest) == []


async def test_generation_requires_the_activity(
    client: AsyncClient, tenants: tuple[UUID, UUID], log_in_as: LogIn
) -> None:
    await log_in_as(tenants[0])

    response = await client.post("/api/v1/social/calendar")

    assert response.status_code == 409


async def test_only_the_owner_changes_the_profile(
    client: AsyncClient, owner: tuple[UUID, UUID], log_in_as: LogIn
) -> None:
    changed = PROFILE.model_dump() | {"tone": "Chaleureux"}
    assert (await client.put("/api/v1/social/profile", json=changed)).status_code == 200
    assert (await client.get("/api/v1/social/profile")).json() == changed

    await log_in_as(owner[0], "member")

    assert (await client.put("/api/v1/social/profile", json=changed)).status_code == 403


async def test_weekly_job_plans_the_tenants_that_filled_their_profile(
    owner: tuple[UUID, UUID], claude: FakeClaude
) -> None:
    claude.replies = [tool_reply("proposer_calendrier", calendar())]
    planned = await social_content.tenants_to_plan()
    assert owner[0] in planned and owner[1] not in planned

    await worker.generate_week_task({}, owner[0])
    await worker.generate_week_task({}, owner[0])

    assert len(await rows(owner[0], SocialPost)) == 8
