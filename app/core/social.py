"""Connection of a tenant's Facebook pages and TikTok account."""

from collections.abc import Sequence
from typing import Literal
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import DBAPIError

from app.config import get_settings
from app.connectors.base import (
    ConnectedAccount,
    PagePublisher,
    PageResponder,
    PageStatistics,
    SocialConnector,
    VideoPublisher,
)
from app.connectors.meta import FakeMeta, Meta
from app.connectors.tiktok import FakeTikTok, TikTok
from app.core import crypto, events, security
from app.core.errors import (
    ConnectorUnavailable,
    InvalidOAuthState,
    SocialAccountTaken,
    SocialConnectionFailed,
)
from app.db import tenant_session
from app.models import SocialAccount

Platform = Literal["facebook", "tiktok"]

_LIVE: dict[Platform, type[SocialConnector]] = {"facebook": Meta, "tiktok": TikTok}
_FAKE: dict[Platform, type[SocialConnector]] = {"facebook": FakeMeta, "tiktok": FakeTikTok}


def _live() -> bool:
    """Outside live mode the fakes are used, and production refuses them."""
    settings = get_settings()
    if settings.connectors_mode == "live":
        return True
    if settings.app_env == "prod":
        raise ConnectorUnavailable
    return False


def get_connector(platform: Platform) -> SocialConnector:
    return _LIVE[platform]() if _live() else _FAKE[platform]()


def get_video_publisher() -> VideoPublisher:
    return TikTok() if _live() else FakeTikTok()


def get_page_publisher() -> PagePublisher:
    return Meta() if _live() else FakeMeta()


def get_page_responder() -> PageResponder:
    return Meta() if _live() else FakeMeta()


def get_page_statistics() -> PageStatistics:
    return Meta() if _live() else FakeMeta()


def _redirect_uri(platform: Platform) -> str:
    return f"{get_settings().app_base_url}/api/v1/social/{platform}/callback"


async def start_connection(tenant_id: UUID, platform: Platform) -> str:
    """Return the URL where the user grants access on the social network."""
    connector = get_connector(platform)
    state = await security.create_oauth_state(f"{tenant_id}:{platform}")
    return connector.authorization_url(state, _redirect_uri(platform))


async def finish_connection(tenant_id: UUID, platform: Platform, code: str, state: str) -> None:
    if await security.consume_oauth_state(state) != f"{tenant_id}:{platform}":
        raise InvalidOAuthState
    accounts = await get_connector(platform).connect(code, _redirect_uri(platform))
    if not accounts:
        raise SocialConnectionFailed
    for account in accounts:
        await _save(tenant_id, platform, account)


async def _save(tenant_id: UUID, platform: Platform, account: ConnectedAccount) -> None:
    refresh = account.refresh_token
    values = {
        "name": account.name,
        "access_token_enc": crypto.encrypt(account.access_token),
        "refresh_token_enc": crypto.encrypt(refresh) if refresh else None,
        "token_expires_at": account.expires_at,
        "scopes": account.scopes,
    }
    statement = insert(SocialAccount).values(
        tenant_id=tenant_id, platform=platform, external_id=account.external_id, **values
    )
    upsert = statement.on_conflict_do_update(
        index_elements=["platform", "external_id"], set_={**values, "updated_at": func.now()}
    ).returning(SocialAccount.id)
    try:
        async with tenant_session(tenant_id) as db:
            account_id = await db.scalar(upsert)
            events.record(db, tenant_id, "social_account.connected", "social_account", account_id)
    except DBAPIError as failure:
        # RLS refuses to update the row of another tenant.
        if "row-level security" not in str(failure.orig):
            raise
        raise SocialAccountTaken from failure


async def list_accounts(tenant_id: UUID) -> Sequence[SocialAccount]:
    query = select(SocialAccount).order_by(SocialAccount.platform, SocialAccount.name)
    async with tenant_session(tenant_id) as db:
        return (await db.scalars(query)).all()
