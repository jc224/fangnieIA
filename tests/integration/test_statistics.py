"""Statistics come from the network through the connector, once a day."""

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
import respx
from httpx import AsyncClient
from sqlalchemy import select

from app import worker
from app.connectors.base import PostStatistics
from app.connectors.meta import FakeMeta, Meta
from app.core import leads
from app.core.errors import SocialConnectionFailed
from app.db import tenant_session
from app.models import PostMetric, SocialAccount, SocialInteraction, SocialPost
from tests.conftest import LogIn
from tests.integration.test_meta_webhooks import add_page

GRAPH = "https://graph.facebook.com/v27.0"
URL = "/api/v1/social/statistics"


@pytest.fixture
def audience(monkeypatch: pytest.MonkeyPatch) -> dict[str, int]:
    """Reactions of each publication, by its identifier on Facebook."""
    reactions: dict[str, int] = {}

    async def post_statistics(
        self: FakeMeta, external_id: str, token: str, *, photo: bool
    ) -> PostStatistics:
        count = reactions[external_id]
        return PostStatistics(f"story-{external_id}", 100, 120, None, count, 0, 0)

    monkeypatch.setattr(FakeMeta, "post_statistics", post_statistics)
    monkeypatch.setattr("app.core.crypto.decrypt", lambda value: "page-token")
    return reactions


async def _publish(tenant_id: UUID, name: str, age: int = 1) -> UUID:
    when = datetime.now(UTC) - timedelta(days=age)
    async with tenant_session(tenant_id) as db:
        account_id = (await db.scalars(select(SocialAccount.id))).one()
        post = SocialPost(
            tenant_id=tenant_id,
            account_id=account_id,
            platform="facebook",
            status="published",
            theme="Astuce",
            format="text",
            text=name,
            text_soussou="",
            hashtags=[],
            call_to_action="",
            media_idea="",
            scheduled_at=when,
            published_at=when,
            external_post_id=name,
        )
        db.add(post)
    return post.id


async def _comment_from_prospect(tenant_id: UUID, story_id: str) -> None:
    async with tenant_session(tenant_id) as db:
        account_id = (await db.scalars(select(SocialAccount.id))).one()
        item = SocialInteraction(
            tenant_id=tenant_id,
            account_id=account_id,
            kind="comment",
            external_id=uuid4().hex,
            author_external_id="person-1",
            post_external_id=story_id,
            text="C'est combien ?",
            received_at=datetime.now(UTC),
        )
        db.add(item)
        await db.flush()
        await leads.create_lead(db, item)


async def test_report_ranks_the_publications_of_the_week(
    client: AsyncClient, tenants: tuple[UUID, UUID], log_in_as: LogIn, audience: dict[str, int]
) -> None:
    await log_in_as(tenants[0])
    await add_page(tenants[0])
    audience |= {"a": 9, "b": 7, "c": 5, "d": 3, "e": 1, "old": 50}
    ids = {name: str(await _publish(tenants[0], name)) for name in "abcde"}
    ids["old"] = str(await _publish(tenants[0], "old", age=10))
    await _publish(tenants[0], "forgotten", age=100)

    await worker.collect_statistics_task({})
    audience["a"] = 10
    await worker.collect_statistics_task({})
    await _comment_from_prospect(tenants[0], "story-b")

    report = (await client.get(URL)).json()
    posts = {one["text"]: one for one in report["posts"]}
    assert sorted(posts) == ["a", "b", "c", "d", "e", "old"]
    assert (posts["a"]["interactions"], posts["a"]["reach"], posts["a"]["clicks"]) == (
        10,
        100,
        None,
    )
    assert (posts["b"]["prospects"], posts["a"]["prospects"]) == (1, 0)
    assert report["top"] == [ids["a"], ids["b"], ids["c"]]
    assert report["flop"] == [ids["e"], ids["d"]]
    async with tenant_session(tenants[0]) as db:
        assert len((await db.scalars(select(PostMetric))).all()) == 6

    await log_in_as(tenants[1])
    assert (await client.get(URL)).json() == {"posts": [], "top": [], "flop": []}


async def test_a_failing_publication_does_not_stop_the_collection(
    tenants: tuple[UUID, UUID], redis_database: None, audience: dict[str, int]
) -> None:
    await add_page(tenants[0])
    audience["known"] = 2
    await _publish(tenants[0], "unknown")
    await _publish(tenants[0], "known")

    await worker.collect_statistics_task({})

    async with tenant_session(tenants[0]) as db:
        assert [one.reactions for one in await db.scalars(select(PostMetric))] == [2]


COUNTS = {
    "reactions": {"summary": {"total_count": 4}},
    "comments": {"summary": {"total_count": 2}},
}


def _insight(name: str, value: int) -> dict[str, object]:
    return {"name": name, "period": "lifetime", "values": [{"value": value}]}


async def test_graph_requests_of_the_statistics_of_a_photo() -> None:
    values = [
        _insight("post_total_media_view_unique", 80),
        _insight("post_media_view", 95),
        _insight("post_clicks", 6),
    ]
    with respx.mock(base_url=GRAPH) as graph:
        story = graph.get("/photo-1", params={"fields": "page_story_id"})
        story.respond(json={"page_story_id": "p_1"})
        graph.get("/p_1/insights").respond(json={"data": values})
        graph.get("/p_1").respond(json=COUNTS | {"shares": {"count": 1}})

        found = await Meta().post_statistics("photo-1", "token", photo=True)

        assert found == PostStatistics("p_1", 80, 95, 6, 4, 2, 1)
        query = graph.calls[-1].request.url.params
        assert query["metric"] == "post_total_media_view_unique,post_media_view,post_clicks"


async def test_counts_are_kept_when_insights_are_refused() -> None:
    with respx.mock(base_url=GRAPH) as graph:
        graph.get("/p_1/insights").respond(400, json={"error": {}})
        graph.get("/p_1").respond(json=COUNTS)

        found = await Meta().post_statistics("p_1", "token", photo=False)

        assert found == PostStatistics("p_1", None, None, None, 4, 2, 0)
        graph.get("/p_1").respond(400, json={"error": {}})
        with pytest.raises(SocialConnectionFailed):
            await Meta().post_statistics("p_1", "token", photo=False)


async def test_graph_request_of_a_private_reply() -> None:
    with respx.mock(base_url=GRAPH) as graph:
        route = graph.post("/p-1/messages").respond(json={"message_id": "mid.1"})

        await Meta().send_private_reply("p-1", "token", "c-1", "Bonjour")

        assert route.calls[0].request.content == (
            b'{"recipient":{"comment_id":"c-1"},"message":{"text":"Bonjour"}}'
        )
