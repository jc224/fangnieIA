"""What every social network connector provides."""

import logging
from dataclasses import dataclass
from datetime import datetime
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

    async def send_private_reply(
        self, page_id: str, token: str, comment_id: str, message: str
    ) -> None:
        """One private message to the author of a comment, at most 7 days after it."""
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
