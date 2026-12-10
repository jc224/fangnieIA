"""TikTok Login Kit for web, API v2 (documentation read on 2026-12-09).

https://developers.tiktok.com/doc/login-kit-web
https://developers.tiktok.com/docs/en/oauth-get-a-user-access-token
https://developers.tiktok.com/doc/tiktok-api-v2-get-user-info
"""

from datetime import UTC, datetime, timedelta
from urllib.parse import urlencode

from app.config import get_settings
from app.connectors.base import ConnectedAccount, call_api, require_settings
from app.core.errors import SocialConnectionFailed

SCOPES = ["user.info.basic", "video.publish"]
AUTHORIZE_URL = "https://www.tiktok.com/v2/auth/authorize/"
API_URL = "https://open.tiktokapis.com/v2"


class TikTok:
    def __init__(self) -> None:
        settings = get_settings()
        require_settings(settings.tiktok_client_key, settings.tiktok_client_secret)
        self.client_key = settings.tiktok_client_key
        self.client_secret = settings.tiktok_client_secret

    def authorization_url(self, state: str, redirect_uri: str) -> str:
        query = urlencode(
            {
                "client_key": self.client_key,
                "response_type": "code",
                "scope": ",".join(SCOPES),
                "redirect_uri": redirect_uri,
                "state": state,
            }
        )
        return f"{AUTHORIZE_URL}?{query}"

    async def connect(self, code: str, redirect_uri: str) -> list[ConnectedAccount]:
        tokens = await call_api(
            "POST",
            f"{API_URL}/oauth/token/",
            data={
                "client_key": self.client_key,
                "client_secret": self.client_secret,
                "code": code,
                "grant_type": "authorization_code",
                "redirect_uri": redirect_uri,
            },
        )
        try:
            profile = await call_api(
                "GET",
                f"{API_URL}/user/info/",
                params={"fields": "open_id,display_name"},
                headers={"Authorization": f"Bearer {tokens['access_token']}"},
            )
            # The connection lasts as long as the refresh token, not the 2 hour access token.
            expires_at = datetime.now(UTC) + timedelta(seconds=tokens["refresh_expires_in"])
            account = ConnectedAccount(
                tokens["open_id"],
                profile["data"]["user"]["display_name"],
                tokens["access_token"],
                tokens["refresh_token"],
                expires_at,
                tokens["scope"].split(","),
            )
        except KeyError as failure:
            raise SocialConnectionFailed from failure
        return [account]


class FakeTikTok:
    """Sends the browser straight back to the callback; nothing reaches TikTok."""

    def authorization_url(self, state: str, redirect_uri: str) -> str:
        return f"{redirect_uri}?{urlencode({'code': 'fake-code', 'state': state})}"

    async def connect(self, code: str, redirect_uri: str) -> list[ConnectedAccount]:
        account = ConnectedAccount(
            "fake-open-id",
            "FANGNI AI (démo)",
            "fake-access-token",
            "fake-refresh-token",
            datetime.now(UTC) + timedelta(days=180),
            SCOPES,
        )
        return [account]
