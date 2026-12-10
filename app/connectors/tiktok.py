"""TikTok Login Kit and Content Posting API (Direct Post), API v2.

Login read on 2026-12-09, publication on 2026-12-10.

https://developers.tiktok.com/doc/login-kit-web
https://developers.tiktok.com/docs/en/oauth-get-a-user-access-token
https://developers.tiktok.com/doc/tiktok-api-v2-get-user-info
https://developers.tiktok.com/docs/en/oauth-refresh-a-user-access-token
https://developers.tiktok.com/doc/content-posting-api-reference-query-creator-info
https://developers.tiktok.com/doc/content-posting-api-reference-direct-post
https://developers.tiktok.com/doc/content-posting-api-media-transfer-guide
https://developers.tiktok.com/doc/content-posting-api-reference-get-video-status
"""

from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

import httpx

from app.config import get_settings
from app.connectors.base import (
    ConnectedAccount,
    CreatorInfo,
    RefreshedTokens,
    VideoPost,
    call_api,
    require_settings,
)
from app.core.errors import SocialConnectionFailed, TikTokRefused

SCOPES = ["user.info.basic", "video.publish"]
AUTHORIZE_URL = "https://www.tiktok.com/v2/auth/authorize/"
API_URL = "https://open.tiktokapis.com/v2"
# A chunk is 5 to 64 MB and the last one takes the remainder (128 MB at most).
CHUNK_BYTES = 10 * 1024 * 1024
UPLOAD_TIMEOUT_SECONDS = 120


def chunk_ranges(size: int) -> list[tuple[int, int]]:
    """First and last byte of each chunk; a small file is sent in one piece."""
    count = max(size // CHUNK_BYTES, 1)
    starts = [index * CHUNK_BYTES for index in range(count)]
    return list(zip(starts, [start - 1 for start in starts[1:]] + [size - 1], strict=True))


async def _post(token: str, path: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
    """Errors keep only TikTok's code, never the token nor the URL."""
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json; charset=UTF-8",
    }
    try:
        async with httpx.AsyncClient(timeout=UPLOAD_TIMEOUT_SECONDS) as client:
            response = await client.post(f"{API_URL}{path}", headers=headers, json=body)
        answer = response.json()
        code = answer["error"]["code"]
        data: dict[str, Any] = answer.get("data") or {}
    except (httpx.HTTPError, ValueError, KeyError, TypeError) as failure:
        raise SocialConnectionFailed from failure
    if code != "ok" or response.is_error:
        raise TikTokRefused(str(code))
    return data


def _size(video: Path) -> int:
    return video.stat().st_size


async def _upload(url: str, video: Path, mime: str) -> None:
    """Chunks go one after the other, as TikTok requires."""
    size = _size(video)
    try:
        async with httpx.AsyncClient(timeout=UPLOAD_TIMEOUT_SECONDS) as client:
            with video.open("rb") as content:
                for first, last in chunk_ranges(size):
                    headers = {
                        "Content-Type": mime,
                        "Content-Range": f"bytes {first}-{last}/{size}",
                    }
                    chunk = content.read(last - first + 1)
                    response = await client.put(url, content=chunk, headers=headers)
                    if response.status_code not in (201, 206):
                        raise SocialConnectionFailed
    except httpx.HTTPError as failure:
        raise SocialConnectionFailed from failure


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

    async def refresh(self, refresh_token: str) -> RefreshedTokens:
        tokens = await call_api(
            "POST",
            f"{API_URL}/oauth/token/",
            data={
                "client_key": self.client_key,
                "client_secret": self.client_secret,
                "grant_type": "refresh_token",
                "refresh_token": refresh_token,
            },
        )
        try:
            expires_at = datetime.now(UTC) + timedelta(seconds=tokens["refresh_expires_in"])
            return RefreshedTokens(tokens["access_token"], tokens["refresh_token"], expires_at)
        except KeyError as failure:
            raise SocialConnectionFailed from failure

    async def creator_info(self, token: str) -> CreatorInfo:
        data = await _post(token, "/post/publish/creator_info/query/")
        try:
            return CreatorInfo(
                nickname=data["creator_nickname"],
                privacy_options=data["privacy_level_options"],
                comment_disabled=data["comment_disabled"],
                duet_disabled=data["duet_disabled"],
                stitch_disabled=data["stitch_disabled"],
                max_duration_s=data["max_video_post_duration_sec"],
            )
        except KeyError as failure:
            raise SocialConnectionFailed from failure

    async def publish_video(self, token: str, video: Path, mime: str, post: VideoPost) -> str:
        size = _size(video)
        ranges = chunk_ranges(size)
        body = {
            "post_info": {
                "title": post.caption,
                "privacy_level": post.privacy_level,
                "disable_comment": not post.allow_comment,
                "disable_duet": not post.allow_duet,
                "disable_stitch": not post.allow_stitch,
                "brand_organic_toggle": post.your_brand,
                "brand_content_toggle": post.branded,
            },
            "source_info": {
                "source": "FILE_UPLOAD",
                "video_size": size,
                "chunk_size": CHUNK_BYTES if len(ranges) > 1 else size,
                "total_chunk_count": len(ranges),
            },
        }
        data = await _post(token, "/post/publish/video/init/", body)
        try:
            publish_id, upload_url = str(data["publish_id"]), str(data["upload_url"])
        except KeyError as failure:
            raise SocialConnectionFailed from failure
        await _upload(upload_url, video, mime)
        return publish_id

    async def video_status(self, token: str, publish_id: str) -> tuple[str, str | None]:
        data = await _post(token, "/post/publish/status/fetch/", {"publish_id": publish_id})
        try:
            return str(data["status"]), data.get("fail_reason")
        except KeyError as failure:
            raise SocialConnectionFailed from failure


class FakeTikTok:
    """Sends the browser straight back to the callback; nothing reaches TikTok."""

    def authorization_url(self, state: str, redirect_uri: str) -> str:
        return f"{redirect_uri}?{urlencode({'code': 'fake-code', 'state': state})}"

    async def connect(self, code: str, redirect_uri: str) -> list[ConnectedAccount]:
        account = ConnectedAccount(
            "fake-open-id",
            "Fangnie (démo)",
            "fake-access-token",
            "fake-refresh-token",
            datetime.now(UTC) + timedelta(days=180),
            SCOPES,
        )
        return [account]

    async def refresh(self, refresh_token: str) -> RefreshedTokens:
        expires_at = datetime.now(UTC) + timedelta(days=180)
        return RefreshedTokens("fake-access-token", "fake-refresh-token", expires_at)

    async def creator_info(self, token: str) -> CreatorInfo:
        """A private account, the only kind an application not yet audited can use."""
        options = ["FOLLOWER_OF_CREATOR", "MUTUAL_FOLLOW_FRIENDS", "SELF_ONLY"]
        return CreatorInfo("Fangnie (démo)", options, False, True, True, 600)

    async def publish_video(self, token: str, video: Path, mime: str, post: VideoPost) -> str:
        return "fake-publish-id"

    async def video_status(self, token: str, publish_id: str) -> tuple[str, str | None]:
        return "PUBLISH_COMPLETE", None
