from urllib.parse import parse_qs, urlsplit
from uuid import UUID

import httpx
import pytest
import respx
from httpx import AsyncClient
from sqlalchemy import create_engine, select, text

from app.config import get_settings
from app.connectors.meta import Meta
from app.connectors.tiktok import TikTok
from app.core import crypto
from app.core.errors import SocialConnectionFailed
from app.db import tenant_session
from app.models import ApprovalRequest, SocialAccount
from tests.conftest import LogIn

REDIRECT = "http://localhost:5173/reseaux?connexion="


@pytest.fixture(autouse=True)
def clean_accounts(migrated_database: None) -> None:
    """The fake accounts have fixed ids and a page belongs to a single tenant."""
    with create_engine(get_settings().database_owner_url).begin() as connection:
        connection.execute(text("TRUNCATE social_account CASCADE"))


async def callback_url(client: AsyncClient, platform: str) -> str:
    response = await client.post(f"/api/v1/social/{platform}/connect")
    url = urlsplit(response.json()["authorization_url"])
    return f"{url.path}?{url.query}"


async def connect(client: AsyncClient, platform: str) -> str:
    response = await client.get(await callback_url(client, platform))
    assert response.status_code == 303
    return response.headers["location"].removeprefix(REDIRECT)


async def stored_accounts(tenant_id: UUID) -> list[SocialAccount]:
    async with tenant_session(tenant_id) as db:
        return list(await db.scalars(select(SocialAccount)))


@pytest.mark.parametrize("platform", ["facebook", "tiktok"])
async def test_owner_connects_an_account_with_encrypted_tokens(
    client: AsyncClient, tenants: tuple[UUID, UUID], log_in_as: LogIn, platform: str
) -> None:
    await log_in_as(tenants[0])

    assert await connect(client, platform) == "ok"
    assert await connect(client, platform) == "ok"

    [account] = await stored_accounts(tenants[0])
    assert b"fake" not in account.access_token_enc
    assert crypto.decrypt(account.access_token_enc).startswith("fake-")
    listed = (await client.get("/api/v1/social/accounts")).json()
    expected = {"id": str(account.id), "platform": platform, "name": "FANGNI AI (démo)"}
    assert listed == [{**expected, "status": "connected"}]
    async with tenant_session(tenants[0]) as db:
        assert list(await db.scalars(select(ApprovalRequest))) == []


async def test_a_state_works_once_and_only_for_its_tenant(
    client: AsyncClient, tenants: tuple[UUID, UUID], log_in_as: LogIn
) -> None:
    await log_in_as(tenants[0])
    url = await callback_url(client, "facebook")
    await log_in_as(tenants[1])
    assert (await client.get(url)).headers["location"] == REDIRECT + "echec"

    await log_in_as(tenants[0])
    assert (await client.get(url)).headers["location"] == REDIRECT + "echec"
    refused = await client.get("/api/v1/social/facebook/callback?error=access_denied")
    assert refused.headers["location"] == REDIRECT + "echec"
    assert await stored_accounts(tenants[0]) == []


async def test_other_tenant_cannot_see_or_take_an_account(
    client: AsyncClient, tenants: tuple[UUID, UUID], log_in_as: LogIn
) -> None:
    await log_in_as(tenants[0])
    await connect(client, "facebook")
    await log_in_as(tenants[1])

    assert (await client.get("/api/v1/social/accounts")).json() == []
    assert await connect(client, "facebook") == "prise"
    assert len(await stored_accounts(tenants[0])) == 1
    assert await stored_accounts(tenants[1]) == []


async def test_only_an_owner_with_the_csrf_token_connects(
    client: AsyncClient, tenants: tuple[UUID, UUID], log_in_as: LogIn
) -> None:
    url = "/api/v1/social/facebook/connect"
    assert (await client.post(url)).status_code == 401
    await log_in_as(tenants[0], role="member")
    assert (await client.post(url)).status_code == 403
    await log_in_as(tenants[0])
    del client.headers["X-CSRF-Token"]
    assert (await client.post(url)).status_code == 403


async def test_fake_connector_is_refused_in_production(
    client: AsyncClient,
    tenants: tuple[UUID, UUID],
    log_in_as: LogIn,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    await log_in_as(tenants[0])
    monkeypatch.setattr(get_settings(), "app_env", "prod")

    assert (await client.post("/api/v1/social/facebook/connect")).status_code == 503


@respx.mock
async def test_meta_connector_returns_page_tokens_and_subscribes_the_page() -> None:
    graph = "https://graph.facebook.com/v27.0"
    respx.get(f"{graph}/oauth/access_token").mock(
        side_effect=[
            httpx.Response(200, json={"access_token": "short"}),
            httpx.Response(200, json={"access_token": "long"}),
        ]
    )
    permissions = [
        {"permission": "pages_show_list", "status": "granted"},
        {"permission": "pages_messaging", "status": "declined"},
    ]
    respx.get(f"{graph}/me/permissions").respond(json={"data": permissions})
    page = {"id": "42", "name": "FANGNI AI", "access_token": "page-token"}
    respx.get(f"{graph}/me/accounts").respond(json={"data": [page]})
    subscribe = respx.post(f"{graph}/42/subscribed_apps").respond(json={"success": True})

    [account] = await Meta().connect("code", "https://app.example/callback")

    assert (account.external_id, account.access_token) == ("42", "page-token")
    assert account.scopes == ["pages_show_list"]
    sent = parse_qs(subscribe.calls.last.request.content.decode())
    assert sent == {"subscribed_fields": ["feed,messages"], "access_token": ["page-token"]}


@respx.mock
async def test_tiktok_connector_reads_the_tokens_and_the_profile() -> None:
    tokens = {
        "access_token": "access",
        "refresh_token": "refresh",
        "refresh_expires_in": 1000,
        "open_id": "open-1",
        "scope": "user.info.basic,video.publish",
    }
    respx.post("https://open.tiktokapis.com/v2/oauth/token/").respond(json=tokens)
    user = {"data": {"user": {"display_name": "FANGNI"}}}
    respx.get("https://open.tiktokapis.com/v2/user/info/").respond(json=user)

    [account] = await TikTok().connect("code", "https://app.example/callback")

    assert (account.external_id, account.name) == ("open-1", "FANGNI")
    assert account.refresh_token == "refresh"
    assert account.expires_at is not None


@respx.mock
async def test_a_provider_error_fails_the_connection() -> None:
    respx.post("https://open.tiktokapis.com/v2/oauth/token/").respond(
        json={"error": "invalid_grant", "error_description": "bad code"}
    )

    with pytest.raises(SocialConnectionFailed):
        await TikTok().connect("code", "https://app.example/callback")
