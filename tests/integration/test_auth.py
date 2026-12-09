import re
from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest
from httpx import ASGITransport, AsyncClient, Response
from sqlalchemy import delete, select, update

from app.config import get_settings
from app.db import global_session
from app.main import create_app
from app.models import AppUser, LoginCode, Membership, Tenant

UNKNOWN_PHONE = "+224699999999"


async def add_user(tenant_id: UUID, role: str) -> str:
    phone = f"+2246{tenant_id.int % 10**7:07d}{role == 'owner':d}"
    async with global_session() as db:
        user = AppUser(name=role, phone=phone)
        db.add(user)
        await db.flush()
        db.add(Membership(tenant_id=tenant_id, user_id=user.id, role=role))
    return phone


async def request_code(
    client: AsyncClient, caplog: pytest.LogCaptureFixture, phone: str
) -> tuple[Response, str | None]:
    caplog.clear()
    caplog.set_level("INFO")
    response = await client.post("/api/v1/auth/request-code", json={"phone": phone})
    match = re.search(r"login code (\d{6})", caplog.text)
    return response, match.group(1) if match else None


async def verify(client: AsyncClient, phone: str, code: str) -> Response:
    return await client.post("/api/v1/auth/verify", json={"phone": phone, "code": code})


async def log_in(client: AsyncClient, caplog: pytest.LogCaptureFixture, phone: str) -> Response:
    _, code = await request_code(client, caplog, phone)
    assert code
    return await verify(client, phone, code)


def wrong(code: str) -> str:
    return f"{(int(code) + 1) % 10**6:06d}"


async def test_login_then_me_then_logout(
    client: AsyncClient, tenants: tuple[UUID, UUID], caplog: pytest.LogCaptureFixture
) -> None:
    phone = await add_user(tenants[0], "member")

    response = await log_in(client, caplog, phone)

    assert response.status_code == 200
    cookie = response.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=lax" in cookie
    me = (await client.get("/api/v1/me")).json()
    assert (me["tenant_id"], me["role"], me["phone"]) == (str(tenants[0]), "member", phone)

    assert (await client.post("/api/v1/auth/logout")).status_code == 403
    token = client.cookies["fangni_session"]
    headers = {"X-CSRF-Token": me["csrf_token"]}
    assert (await client.post("/api/v1/auth/logout", headers=headers)).status_code == 204
    client.cookies.set("fangni_session", token)
    assert (await client.get("/api/v1/me")).status_code == 401


async def test_each_user_only_reaches_its_own_tenant(
    client: AsyncClient, tenants: tuple[UUID, UUID], caplog: pytest.LogCaptureFixture
) -> None:
    for tenant_id in tenants:
        phone = await add_user(tenant_id, "owner")
        response = await log_in(client, caplog, phone)
        assert response.json()["tenant_id"] == str(tenant_id)


async def test_code_is_stored_hashed_and_used_once(
    client: AsyncClient, tenants: tuple[UUID, UUID], caplog: pytest.LogCaptureFixture
) -> None:
    phone = await add_user(tenants[0], "owner")
    _, code = await request_code(client, caplog, phone)
    assert code

    async with global_session() as db:
        stored = await db.scalar(
            select(LoginCode.code_hash).join(AppUser).where(AppUser.phone == phone)
        )
    assert stored and code not in stored
    assert (await verify(client, phone, code)).status_code == 200
    assert (await verify(client, phone, code)).status_code == 401


async def test_code_is_blocked_after_five_wrong_attempts(
    client: AsyncClient, tenants: tuple[UUID, UUID], caplog: pytest.LogCaptureFixture
) -> None:
    phone = await add_user(tenants[0], "owner")
    _, code = await request_code(client, caplog, phone)
    assert code

    for _ in range(5):
        assert (await verify(client, phone, wrong(code))).status_code == 401

    assert (await verify(client, phone, code)).status_code == 401


async def test_expired_code_is_refused(
    client: AsyncClient, tenants: tuple[UUID, UUID], caplog: pytest.LogCaptureFixture
) -> None:
    phone = await add_user(tenants[0], "owner")
    _, code = await request_code(client, caplog, phone)
    assert code
    async with global_session() as db:
        await db.execute(update(LoginCode).values(expires_at=datetime.now(UTC) - timedelta(1)))

    assert (await verify(client, phone, code)).status_code == 401


async def test_sixth_code_within_an_hour_is_refused(
    client: AsyncClient, tenants: tuple[UUID, UUID], caplog: pytest.LogCaptureFixture
) -> None:
    for phone in (await add_user(tenants[0], "owner"), UNKNOWN_PHONE):
        statuses = [(await request_code(client, caplog, phone))[0].status_code for _ in range(6)]
        assert statuses == [202] * 5 + [429]


async def test_one_address_gets_twenty_codes_per_hour(
    client: AsyncClient, migrated_database: None, dispose_engines: None
) -> None:
    async def request(source: AsyncClient, number: int) -> int:
        response = await source.post(
            "/api/v1/auth/request-code",
            json={"phone": f"+2246990000{number:02d}"},
            headers={"X-Forwarded-For": f"203.0.113.{number}"},
        )
        return response.status_code

    assert [await request(client, n) for n in range(21)] == [202] * 20 + [429]

    transport = ASGITransport(app=create_app(), client=("198.51.100.7", 40000))
    async with AsyncClient(transport=transport, base_url="http://test") as other:
        assert await request(other, 21) == 202


async def test_unknown_number_gets_the_same_answer_and_no_code(
    client: AsyncClient,
    migrated_database: None,
    dispose_engines: None,
    caplog: pytest.LogCaptureFixture,
) -> None:
    response, code = await request_code(client, caplog, UNKNOWN_PHONE)

    assert (response.status_code, code) == (202, None)


async def test_removed_member_or_suspended_tenant_loses_access(
    client: AsyncClient, tenants: tuple[UUID, UUID], caplog: pytest.LogCaptureFixture
) -> None:
    removed = await add_user(tenants[0], "member")
    await log_in(client, caplog, removed)
    async with global_session() as db:
        await db.execute(delete(Membership).where(Membership.tenant_id == tenants[0]))
    assert (await client.get("/api/v1/me")).status_code == 401

    suspended = await add_user(tenants[1], "owner")
    await log_in(client, caplog, suspended)
    async with global_session() as db:
        await db.execute(update(Tenant).where(Tenant.id == tenants[1]).values(status="suspended"))
    assert (await client.get("/api/v1/me")).status_code == 401


@pytest.mark.parametrize("variable", ["CONNECTORS_MODE", "APP_ENV"])
async def test_no_code_is_issued_without_a_real_sender(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch, variable: str
) -> None:
    monkeypatch.setenv(variable, "live" if variable == "CONNECTORS_MODE" else "prod")
    get_settings.cache_clear()
    try:
        response = await client.post("/api/v1/auth/request-code", json={"phone": UNKNOWN_PHONE})
    finally:
        monkeypatch.undo()
        get_settings.cache_clear()

    assert response.status_code == 503
