"""What every social network connector provides."""

import logging
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Protocol

import httpx

from app.core.errors import ConnectorUnavailable, SocialConnectionFailed

# httpx logs full URLs at INFO level, and OAuth URLs carry secrets.
logging.getLogger("httpx").setLevel(logging.WARNING)

TIMEOUT_SECONDS = 15


@dataclass(frozen=True)
class ConnectedAccount:
    external_id: str
    name: str
    access_token: str
    refresh_token: str | None
    # When the user has to connect again; None if the connection does not expire.
    expires_at: datetime | None
    scopes: list[str]


class SocialConnector(Protocol):
    def authorization_url(self, state: str, redirect_uri: str) -> str: ...

    async def connect(self, code: str, redirect_uri: str) -> list[ConnectedAccount]: ...


class PagePublisher(Protocol):
    async def publish_post(
        self,
        page_id: str,
        token: str,
        message: str,
        photo: tuple[bytes, str] | None,
        when: datetime | None,
    ) -> str:
        """Publish now, or at `when`; return the identifier given by the network."""
        ...

    async def is_published(self, external_id: str, token: str, *, photo: bool) -> bool: ...


class PageResponder(Protocol):
    """Answers to people who wrote to the page first."""

    async def reply_to_comment(self, comment_id: str, token: str, message: str) -> None: ...

    async def hide_comment(self, comment_id: str, token: str) -> None: ...

    async def send_message(self, page_id: str, token: str, recipient_id: str, message: str) -> None:
        """Only within the standard messaging window, which the caller checks."""
        ...

    async def send_file(
        self, page_id: str, token: str, recipient_id: str, name: str, content: bytes, mime: str
    ) -> None:
        """Only within the standard messaging window, which the caller checks."""
        ...

    async def send_private_reply(
        self, page_id: str, token: str, comment_id: str, message: str
    ) -> str | None:
        """One private message to the author of a comment, at most 7 days after it.

        Return the identifier of the person for private messages, when the network gives it.
        """
        ...


@dataclass(frozen=True)
class PostStatistics:
    story_id: str
    # None when the network does not give the value.
    reach: int | None
    views: int | None
    clicks: int | None
    reactions: int
    comments: int
    shares: int


class PageStatistics(Protocol):
    async def post_statistics(self, external_id: str, token: str, *, photo: bool) -> PostStatistics:
        """Totals of one publication since it was published."""
        ...


@dataclass(frozen=True)
class RefreshedTokens:
    access_token: str
    refresh_token: str
    # When the user has to connect again.
    expires_at: datetime


@dataclass(frozen=True)
class CreatorInfo:
    nickname: str
    privacy_options: list[str]
    comment_disabled: bool
    duet_disabled: bool
    stitch_disabled: bool
    max_duration_s: int


@dataclass(frozen=True)
class VideoPost:
    caption: str
    privacy_level: str
    allow_comment: bool
    allow_duet: bool
    allow_stitch: bool
    your_brand: bool
    branded: bool


class VideoPublisher(Protocol):
    async def refresh(self, refresh_token: str) -> RefreshedTokens: ...

    async def creator_info(self, token: str) -> CreatorInfo: ...

    async def publish_video(self, token: str, video: Path, mime: str, post: VideoPost) -> str:
        """Send the file; return the identifier used to follow the publication."""
        ...

    async def video_status(self, token: str, publish_id: str) -> tuple[str, str | None]:
        """Status given by the network, and the reason of a failure."""
        ...


def require_settings(*values: str) -> None:
    if not all(values):
        raise ConnectorUnavailable


async def call_api(method: str, url: str, **options: Any) -> dict[str, Any]:
    """The errors never carry the URL or the body, which may hold secrets."""
    try:
        async with httpx.AsyncClient(timeout=TIMEOUT_SECONDS) as client:
            response = await client.request(method, url, **options)
        body = response.json()
    except (httpx.HTTPError, ValueError) as failure:
        raise SocialConnectionFailed from failure
    if response.is_error or not isinstance(body, dict):
        raise SocialConnectionFailed
    return body
