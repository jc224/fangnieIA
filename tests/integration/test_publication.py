from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import httpx
import pytest
import respx
from httpx import AsyncClient
from sqlalchemy import create_engine, select, text, update

from app import worker
from app.config import get_settings
from app.connectors.meta import FakeMeta, Meta
from app.core import approvals, publication, social_content
from app.core.errors import SocialConnectionFailed
from app.db import tenant_session
from app.models import ApprovalRequest, SocialPost
from app.schemas.social import BusinessProfile
from tests.conftest import LogIn

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 20
GRAPH = "https://graph.facebook.com/v27.0"
MESSAGE = "Une démo gratuite, sans engagement\n\nÉcrivez-nous\n\n#Guinée"
SOON, LATER = timedelta(minutes=-1), timedelta(days=3)


class SpyMeta:
    """Records what would reach Facebook."""

    def __init__(self) -> None:
        self.sent: list[tuple[str, bool, datetime | None]] = []
        self.published = True
        self.broken = False


@pytest.fixture
def facebook(monkeypatch: pytest.MonkeyPatch) -> SpyMeta:
    spy = SpyMeta()

    async def publish_post(
        self: FakeMeta, page: str, token: str, message: str, photo: Any, when: datetime | None
    ) -> str:
        if spy.broken:
            raise SocialConnectionFailed
        spy.sent.append((message, photo is not None, when))
        return "ext-1"

    async def is_published(self: FakeMeta, external_id: str, token: str, *, photo: bool) -> bool:
        return spy.published

    monkeypatch.setattr(FakeMeta, "publish_post", publish_post)
    monkeypatch.setattr(FakeMeta, "is_published", is_published)
    return spy


@pytest.fixture
async def owner(
    client: AsyncClient, tenants: tuple[UUID, UUID], log_in_as: LogIn
) -> tuple[UUID, UUID]:
    # The fake page has a fixed identifier and belongs to a single tenant.
    with create_engine(get_settings().database_owner_url).begin() as connection:
        connection.execute(text("TRUNCATE social_account CASCADE"))
    await log_in_as(tenants[0])
    profile = BusinessProfile(activity="Agence", offer="Démo gratuite sur demande")
    await social_content.save_profile(tenants[0], profile)
    response = await client.post("/api/v1/social/facebook/connect")
    url = response.json()["authorization_url"]
    await client.get(url.removeprefix(get_settings().app_base_url))
    return tenants


async def draft(tenant_id: UUID, delay: timedelta, platform: str = "facebook") -> UUID:
    post = SocialPost(
        tenant_id=tenant_id,
        platform=platform,
        theme="Astuce",
        format="text",
        text="Une démo gratuite, sans engagement",
        text_soussou="Texte soussou",
        hashtags=["#Guinée"],
        call_to_action="Écrivez-nous",
        media_idea="",
        scheduled_at=datetime.now(UTC) + delay,
    )
    return (await social_content.save_post(tenant_id, post)).id


async def stored(tenant_id: UUID, post_id: UUID) -> SocialPost:
    async with tenant_session(tenant_id) as db:
        post = await db.get(SocialPost, post_id)
        assert post is not None
        return post


async def submit(client: AsyncClient, post_id: UUID) -> httpx.Response:
    return await client.post(f"/api/v1/social/posts/{post_id}/submit", json={})


async def pending(client: AsyncClient) -> list[dict[str, Any]]:
    return (await client.get("/api/v1/approvals")).json()


async def approve(client: AsyncClient, tenant_id: UUID, final: str | None = None) -> UUID:
    [request] = await pending(client)
    url = f"/api/v1/approvals/{request['id']}/approve"
    assert (await client.post(url, json={"text": final})).status_code == 200
    await worker.execute_approval_task({}, tenant_id, UUID(request["id"]))
    return UUID(request["id"])


async def submitted_and_approved(client: AsyncClient, tenant_id: UUID, delay: timedelta) -> UUID:
    post_id = await draft(tenant_id, delay)
    await submit(client, post_id)
    await approve(client, tenant_id)
    return post_id


async def move(tenant_id: UUID, post_id: UUID, delay: timedelta) -> None:
    async with tenant_session(tenant_id) as db:
        when = datetime.now(UTC) + delay
        await db.execute(
            update(SocialPost).where(SocialPost.id == post_id).values(scheduled_at=when)
        )


async def test_nothing_is_sent_without_approval(
    client: AsyncClient, owner: tuple[UUID, UUID], facebook: SpyMeta
) -> None:
    post_id = await draft(owner[0], SOON)

    response = await submit(client, post_id)
    await publication.publish_due()
    [request] = await pending(client)
    await worker.execute_approval_task({}, owner[0], UUID(request["id"]))

    assert response.json()["status"] == "pending_approval"
    assert request["text"] == MESSAGE
    assert request["warnings"] == ["sans engagement"]
    assert facebook.sent == []


async def test_existing_drafts_are_flagged(client: AsyncClient, owner: tuple[UUID, UUID]) -> None:
    await draft(owner[0], LATER)

    [post] = (await client.get("/api/v1/social/posts")).json()

    assert post["warnings"] == ["sans engagement"]


async def test_approved_text_is_sent_once_and_cannot_change(
    client: AsyncClient, owner: tuple[UUID, UUID], facebook: SpyMeta
) -> None:
    post_id = await draft(owner[0], SOON)
    await submit(client, post_id)
    assert (await submit(client, post_id)).status_code == 409

    approval_id = await approve(client, owner[0], "Texte corrigé")
    url = f"/api/v1/approvals/{approval_id}"
    assert (await client.patch(url, json={"text": "Autre"})).status_code == 409
    assert (await client.post(f"{url}/approve", json={"text": "Autre"})).status_code == 409
    assert (await submit(client, post_id)).status_code == 409
    photo = await client.put(f"/api/v1/social/posts/{post_id}/photo", content=PNG)
    assert photo.status_code == 409
    await worker.execute_approval_task({}, owner[0], approval_id)
    await publication.publish_due()

    assert facebook.sent == [("Texte corrigé", False, None)]
    post = await stored(owner[0], post_id)
    assert (post.status, post.message) == ("published", "Texte corrigé")


async def test_a_future_post_is_scheduled_then_confirmed(
    client: AsyncClient, owner: tuple[UUID, UUID], facebook: SpyMeta
) -> None:
    post_id = await submitted_and_approved(client, owner[0], LATER)
    await publication.publish_due()

    [(_, _, when)] = facebook.sent
    assert when is not None
    assert (await stored(owner[0], post_id)).status == "scheduled"

    await move(owner[0], post_id, SOON)
    await publication.publish_due()

    assert (await stored(owner[0], post_id)).status == "published"
    assert len(facebook.sent) == 1


@pytest.mark.parametrize("delay", [timedelta(minutes=5), timedelta(days=40)])
async def test_out_of_the_facebook_window_the_cron_sends_later(
    client: AsyncClient, owner: tuple[UUID, UUID], facebook: SpyMeta, delay: timedelta
) -> None:
    post_id = await submitted_and_approved(client, owner[0], delay)
    await publication.publish_due()
    assert facebook.sent == []

    await move(owner[0], post_id, SOON)
    await publication.publish_due()
    await publication.publish_due()

    assert facebook.sent == [(MESSAGE, False, None)]


async def test_a_failure_is_reported_and_not_retried(
    client: AsyncClient,
    owner: tuple[UUID, UUID],
    facebook: SpyMeta,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    queued: list[str] = []

    async def record(task: str, *args: object) -> None:
        queued.append(task)

    monkeypatch.setattr(publication, "enqueue", record)
    facebook.broken = True
    post_id = await submitted_and_approved(client, owner[0], SOON)
    facebook.broken = False
    await publication.publish_due()

    assert (await stored(owner[0], post_id)).status == "failed"
    assert queued.count("notify_publication_failure_task") == 1
    assert facebook.sent == []


async def test_an_unconfirmed_post_is_a_failure(
    client: AsyncClient, owner: tuple[UUID, UUID], facebook: SpyMeta
) -> None:
    post_id = await submitted_and_approved(client, owner[0], LATER)
    facebook.published = False

    await move(owner[0], post_id, timedelta(hours=-1))
    await publication.publish_due()

    assert (await stored(owner[0], post_id)).status == "failed"


async def test_refusal_and_expiry_release_the_post(
    client: AsyncClient, owner: tuple[UUID, UUID], facebook: SpyMeta
) -> None:
    post_id = await draft(owner[0], LATER)
    await submit(client, post_id)
    [request] = await pending(client)
    await client.post(f"/api/v1/approvals/{request['id']}/reject")
    assert (await stored(owner[0], post_id)).status == "rejected"

    await submit(client, post_id)
    async with tenant_session(owner[0]) as db:
        await db.execute(
            update(ApprovalRequest)
            .where(ApprovalRequest.status == "pending")
            .values(expires_at=datetime.now(UTC) - timedelta(minutes=1))
        )
    await approvals.sweep()

    assert (await stored(owner[0], post_id)).status == "draft"
    assert facebook.sent == []


async def test_the_validated_photo_is_the_one_sent(
    client: AsyncClient, owner: tuple[UUID, UUID], facebook: SpyMeta
) -> None:
    post_id = await draft(owner[0], SOON)
    url = f"/api/v1/social/posts/{post_id}/photo"
    assert (await client.put(url, content=b"not a picture")).status_code == 400

    media = (await client.put(url, content=PNG)).json()["media_url"]
    await submit(client, post_id)
    [request] = await pending(client)

    assert request["media_url"] == media
    assert (await client.get(media)).content == PNG
    await approve(client, owner[0])
    assert facebook.sent == [(MESSAGE, True, None)]


async def test_another_tenant_cannot_reach_a_post_or_a_photo(
    client: AsyncClient, owner: tuple[UUID, UUID], log_in_as: LogIn
) -> None:
    post_id = await draft(owner[0], LATER)
    url = f"/api/v1/social/posts/{post_id}/photo"
    media = (await client.put(url, content=PNG)).json()["media_url"]
    await log_in_as(owner[1])

    assert (await submit(client, post_id)).status_code == 404
    assert (await client.put(url, content=PNG)).status_code == 404
    assert (await client.get(media)).status_code == 404
    assert (await submit(client, uuid4())).status_code == 404


async def test_a_page_and_a_facebook_post_are_required(
    client: AsyncClient, tenants: tuple[UUID, UUID], log_in_as: LogIn
) -> None:
    await log_in_as(tenants[0])

    tiktok = await submit(client, await draft(tenants[0], LATER, "tiktok"))
    no_page = await submit(client, await draft(tenants[0], LATER))

    assert (tiktok.status_code, no_page.status_code) == (409, 409)
    async with tenant_session(tenants[0]) as db:
        assert list(await db.scalars(select(ApprovalRequest))) == []


@respx.mock
async def test_meta_connector_publishes_schedules_and_checks() -> None:
    feed = respx.post(f"{GRAPH}/42/feed").respond(json={"id": "42_1"})
    photos = respx.post(f"{GRAPH}/42/photos").respond(json={"id": "7"})
    respx.get(f"{GRAPH}/42_1").respond(json={"is_published": True})
    respx.get(f"{GRAPH}/7").respond(json={"id": "7"})
    when = datetime(2027, 1, 1, tzinfo=UTC)

    assert await Meta().publish_post("42", "token", "Bonjour", None, when) == "42_1"
    assert await Meta().publish_post("42", "token", "Photo", (PNG, "image/png"), None) == "7"

    sent = feed.calls.last.request.content.decode()
    assert "published=false" in sent and f"scheduled_publish_time={int(when.timestamp())}" in sent
    uploaded = photos.calls.last.request.content
    assert b'name="source"' in uploaded and b'name="caption"' in uploaded
    assert await Meta().is_published("42_1", "token", photo=False) is True
    assert await Meta().is_published("7", "token", photo=True) is False


def test_meta_login_uses_the_business_configuration() -> None:
    url = Meta().authorization_url("state", "https://app.example/callback")

    assert "config_id=test-config-id" in url and "scope=" not in url
