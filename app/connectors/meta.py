"""Facebook Login for Business and Pages, Graph API v27.0 (documentation read on 2026-12-10).

https://developers.facebook.com/docs/facebook-login/facebook-login-for-business/
https://developers.facebook.com/docs/facebook-login/guides/advanced/manual-flow/
https://developers.facebook.com/docs/pages-api/posts
https://developers.facebook.com/docs/graph-api/reference/page/photos/
https://developers.facebook.com/docs/graph-api/reference/pagepost/
https://developers.facebook.com/docs/facebook-login/guides/access-tokens/get-long-lived/
https://developers.facebook.com/docs/graph-api/webhooks/getting-started/webhooks-for-pages/
https://developers.facebook.com/docs/graph-api/reference/object/comments/
https://developers.facebook.com/docs/graph-api/reference/comment/
https://developers.facebook.com/docs/messenger-platform/send-messages
https://developers.facebook.com/docs/messenger-platform/send-messages/saving-assets
https://developers.facebook.com/documentation/business-messaging/messenger-platform/send-messages
https://developers.facebook.com/docs/messenger-platform/policy/policy-overview/
https://developers.facebook.com/docs/messenger-platform/discovery/private-replies
https://developers.facebook.com/docs/graph-api/reference/v27.0/insights
https://developers.facebook.com/documentation/pages-api/platforminsights/page/deprecated-metrics
https://developers.facebook.com/docs/graph-api/reference/object/reactions/
"""

import json
import logging
from datetime import datetime
from typing import Any
from urllib.parse import urlencode
from uuid import uuid4

from app.config import get_settings
from app.connectors.base import (
    ConnectedAccount,
    PostStatistics,
    call_api,
    require_settings,
)
from app.core.errors import SocialConnectionFailed

# To tick in the Login for Business configuration; justified in docs/PLATFORMS.md.
SCOPES = [
    "pages_show_list",
    "pages_manage_metadata",
    "pages_read_engagement",
    "pages_read_user_content",
    "pages_manage_posts",
    "pages_manage_engagement",
    "pages_messaging",
    "business_management",
    "read_insights",
]
WEBHOOK_FIELDS = "feed,messages"
# Reach, views and clicks of a publication, in this order.
INSIGHTS = ("post_total_media_view_unique", "post_media_view", "post_clicks")
COUNTS = "shares,reactions.limit(0).summary(total_count),comments.limit(0).summary(true)"

logger = logging.getLogger(__name__)


class Meta:
    def __init__(self) -> None:
        settings = get_settings()
        require_settings(
            settings.meta_app_id, settings.meta_app_secret, settings.meta_login_config_id
        )
        self.config_id = settings.meta_login_config_id
        self.app_id = settings.meta_app_id
        self.app_secret = settings.meta_app_secret
        self.version = settings.meta_graph_version

    def authorization_url(self, state: str, redirect_uri: str) -> str:
        query = urlencode(
            {
                "client_id": self.app_id,
                "redirect_uri": redirect_uri,
                "state": state,
                # The permissions come from the configuration: no `scope` is sent.
                "config_id": self.config_id,
            }
        )
        return f"https://www.facebook.com/{self.version}/dialog/oauth?{query}"

    async def _graph(self, method: str, path: str, **options: Any) -> dict[str, Any]:
        url = f"https://graph.facebook.com/{self.version}/{path}"
        return await call_api(method, url, **options)

    async def _long_lived_user_token(self, code: str, redirect_uri: str) -> str:
        """Page tokens obtained from a long-lived user token do not expire."""
        app = {"client_id": self.app_id, "client_secret": self.app_secret}
        short = await self._graph(
            "GET",
            "oauth/access_token",
            params={**app, "redirect_uri": redirect_uri, "code": code},
        )
        long = await self._graph(
            "GET",
            "oauth/access_token",
            params={
                **app,
                "grant_type": "fb_exchange_token",
                "fb_exchange_token": short["access_token"],
            },
        )
        return str(long["access_token"])

    async def connect(self, code: str, redirect_uri: str) -> list[ConnectedAccount]:
        """Connect the pages the user ticked and subscribe the app to their webhooks."""
        try:
            params = {"access_token": await self._long_lived_user_token(code, redirect_uri)}
            permissions = await self._graph("GET", "me/permissions", params=params)
            granted = [p["permission"] for p in permissions["data"] if p["status"] == "granted"]
            pages = await self._graph("GET", "me/accounts", params={**params, "limit": 100})
            accounts = [
                ConnectedAccount(
                    page["id"], page["name"], page["access_token"], None, None, granted
                )
                for page in pages["data"]
            ]
        except KeyError as failure:
            raise SocialConnectionFailed from failure
        for account in accounts:
            await self._graph(
                "POST",
                f"{account.external_id}/subscribed_apps",
                data={"subscribed_fields": WEBHOOK_FIELDS, "access_token": account.access_token},
            )
        return accounts

    async def publish_post(
        self,
        page_id: str,
        token: str,
        message: str,
        photo: tuple[bytes, str] | None,
        when: datetime | None,
    ) -> str:
        data = {"access_token": token}
        if when is not None:
            data |= {"published": "false", "scheduled_publish_time": str(int(when.timestamp()))}
        files = None
        if photo is None:
            path, data["message"] = f"{page_id}/feed", message
        else:
            path, data["caption"] = f"{page_id}/photos", message
            files = {"source": ("photo", *photo)}
        body = await self._graph("POST", path, data=data, files=files)
        if "id" not in body:
            raise SocialConnectionFailed
        return str(body["id"])

    async def is_published(self, external_id: str, token: str, *, photo: bool) -> bool:
        # A photo has no is_published field; its page story only exists once it is online.
        field = "page_story_id" if photo else "is_published"
        params = {"fields": field, "access_token": token}
        return bool((await self._graph("GET", external_id, params=params)).get(field))

    async def _insights(self, story_id: str, token: str) -> dict[str, int]:
        """Requires read_insights: without it the other counts are still collected."""
        params = {"metric": ",".join(INSIGHTS), "access_token": token}
        try:
            body = await self._graph("GET", f"{story_id}/insights", params=params)
            return {item["name"]: int(item["values"][-1]["value"]) for item in body["data"]}
        except (SocialConnectionFailed, KeyError, IndexError, TypeError, ValueError):
            logger.warning("insights unavailable for %s", story_id)
            return {}

    async def post_statistics(self, external_id: str, token: str, *, photo: bool) -> PostStatistics:
        story_id = external_id
        if photo:
            params = {"fields": "page_story_id", "access_token": token}
            found = await self._graph("GET", external_id, params=params)
            if "page_story_id" not in found:
                raise SocialConnectionFailed
            story_id = str(found["page_story_id"])
        params = {"fields": COUNTS, "access_token": token}
        counts = await self._graph("GET", story_id, params=params)
        insights = await self._insights(story_id, token)
        reach, views, clicks = (insights.get(name) for name in INSIGHTS)
        return PostStatistics(
            story_id,
            reach,
            views,
            clicks,
            reactions=counts.get("reactions", {}).get("summary", {}).get("total_count", 0),
            comments=counts.get("comments", {}).get("summary", {}).get("total_count", 0),
            shares=counts.get("shares", {}).get("count", 0),
        )

    async def reply_to_comment(self, comment_id: str, token: str, message: str) -> None:
        data = {"message": message, "access_token": token}
        if "id" not in await self._graph("POST", f"{comment_id}/comments", data=data):
            raise SocialConnectionFailed

    async def hide_comment(self, comment_id: str, token: str) -> None:
        data = {"is_hidden": "true", "access_token": token}
        if not (await self._graph("POST", comment_id, data=data)).get("success"):
            raise SocialConnectionFailed

    async def send_message(self, page_id: str, token: str, recipient_id: str, message: str) -> None:
        body = {
            "recipient": {"id": recipient_id},
            "messaging_type": "RESPONSE",
            "message": {"text": message},
        }
        await self._send(page_id, token, body)

    async def send_file(
        self, page_id: str, token: str, recipient_id: str, name: str, content: bytes, mime: str
    ) -> None:
        attachment = {"type": "file", "payload": {"is_reusable": False}}
        data = {
            "recipient": json.dumps({"id": recipient_id}),
            "messaging_type": "RESPONSE",
            "message": json.dumps({"attachment": attachment}),
        }
        sent = await self._graph(
            "POST",
            f"{page_id}/messages",
            params={"access_token": token},
            data=data,
            files={"filedata": (name, content, mime)},
        )
        if "message_id" not in sent:
            raise SocialConnectionFailed

    async def send_private_reply(
        self, page_id: str, token: str, comment_id: str, message: str
    ) -> str | None:
        body = {"recipient": {"comment_id": comment_id}, "message": {"text": message}}
        sent = await self._send(page_id, token, body)
        # The Send API answers with the Page-scoped ID of the person.
        return str(sent["recipient_id"]) if "recipient_id" in sent else None

    async def _send(self, page_id: str, token: str, body: dict[str, Any]) -> dict[str, Any]:
        params = {"access_token": token}
        sent = await self._graph("POST", f"{page_id}/messages", params=params, json=body)
        if "message_id" not in sent:
            raise SocialConnectionFailed
        return sent


class FakeMeta:
    """Sends the browser straight back to the callback; nothing reaches Facebook."""

    def authorization_url(self, state: str, redirect_uri: str) -> str:
        return f"{redirect_uri}?{urlencode({'code': 'fake-code', 'state': state})}"

    async def connect(self, code: str, redirect_uri: str) -> list[ConnectedAccount]:
        page = ConnectedAccount(
            "fake-page", "Fangnie (démo)", "fake-page-token", None, None, SCOPES
        )
        return [page]

    async def publish_post(
        self,
        page_id: str,
        token: str,
        message: str,
        photo: tuple[bytes, str] | None,
        when: datetime | None,
    ) -> str:
        logger.info("fake Facebook post on %s (photo: %s, at: %s)", page_id, bool(photo), when)
        return f"fake-{uuid4().hex}"

    async def is_published(self, external_id: str, token: str, *, photo: bool) -> bool:
        return True

    async def reply_to_comment(self, comment_id: str, token: str, message: str) -> None:
        logger.info("fake Facebook reply to a comment")

    async def hide_comment(self, comment_id: str, token: str) -> None:
        logger.info("fake Facebook hiding of a comment")

    async def send_message(self, page_id: str, token: str, recipient_id: str, message: str) -> None:
        logger.info("fake Messenger reply from page %s", page_id)

    async def send_file(
        self, page_id: str, token: str, recipient_id: str, name: str, content: bytes, mime: str
    ) -> None:
        logger.info("fake Messenger file from page %s", page_id)

    async def send_private_reply(
        self, page_id: str, token: str, comment_id: str, message: str
    ) -> str | None:
        logger.info("fake private reply from page %s", page_id)
        return f"fake-psid-{comment_id}"

    async def post_statistics(self, external_id: str, token: str, *, photo: bool) -> PostStatistics:
        # No invented figures: a fake publication has no audience.
        return PostStatistics(external_id, None, None, None, 0, 0, 0)
