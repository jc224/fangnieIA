"""WhatsApp Cloud API, Graph API v25.0 (documentation read on 2026-12-12).

A free text is accepted only within 24 h of the last message of the person; outside, only a
template approved by Meta is. The caller checks the window, the API refuses what is outside.

https://developers.facebook.com/docs/whatsapp/cloud-api/guides/send-messages
https://developers.facebook.com/documentation/business-messaging/whatsapp/templates/overview
https://developers.facebook.com/documentation/business-messaging/whatsapp/templates/authentication-templates/copy-code-button-authentication-templates
https://developers.facebook.com/documentation/business-messaging/whatsapp/messages/document-messages
https://developers.facebook.com/docs/whatsapp/cloud-api/reference/media
"""

import logging
import mimetypes
from typing import Any

from app.config import get_settings
from app.connectors.base import call_api, require_settings
from app.core.errors import MessagingUnavailable, SocialConnectionFailed

logger = logging.getLogger(__name__)

TEMPLATE_LANGUAGE = "fr"
LOGIN_TEXT = (
    "{code} est votre code de connexion Fangnie. "
    "Il expire dans 5 minutes. Ne le partagez avec personne."
)


class WhatsApp:
    def __init__(self) -> None:
        settings = get_settings()
        require_settings(settings.whatsapp_phone_number_id, settings.whatsapp_token)
        self.phone_number_id = settings.whatsapp_phone_number_id
        self.headers = {"Authorization": f"Bearer {settings.whatsapp_token}"}
        self.base_url = f"https://graph.facebook.com/{settings.whatsapp_graph_version}"

    async def _call(self, path: str, **options: Any) -> dict[str, Any]:
        """Errors never carry the URL, the token nor the content of the message."""
        url = f"{self.base_url}/{self.phone_number_id}/{path}"
        try:
            return await call_api("POST", url, headers=self.headers, **options)
        except SocialConnectionFailed as failure:
            raise MessagingUnavailable from failure

    async def _send(self, phone: str, kind: str, content: dict[str, Any]) -> None:
        body = {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": phone,
            "type": kind,
            kind: content,
        }
        await self._call("messages", json=body)

    async def send_login_code(self, phone: str, code: str) -> None:
        """The code goes in the body and in the button, as the template requires."""
        name = get_settings().whatsapp_login_template
        if not name:
            await self.send_text(phone, LOGIN_TEXT.format(code=code))
            return
        parameters = [{"type": "text", "text": code}]
        components = [
            {"type": "body", "parameters": parameters},
            {"type": "button", "sub_type": "url", "index": "0", "parameters": parameters},
        ]
        template = {
            "name": name,
            "language": {"code": TEMPLATE_LANGUAGE},
            "components": components,
        }
        await self._send(phone, "template", template)

    async def send_text(self, phone: str, text: str) -> None:
        await self._send(phone, "text", {"body": text})

    async def send_message(self, phone: str, text: str) -> None:
        await self.send_text(phone, text)

    async def send_document(self, phone: str, name: str, content: bytes, caption: str) -> None:
        mime = mimetypes.guess_type(name)[0] or "application/octet-stream"
        uploaded = await self._call(
            "media",
            data={"messaging_product": "whatsapp"},
            files={"file": (name, content, mime)},
        )
        try:
            media_id = str(uploaded["id"])
        except KeyError as failure:
            raise MessagingUnavailable from failure
        await self._send(phone, "document", {"id": media_id, "filename": name, "caption": caption})

    async def send_template(self, phone: str, name: str) -> None:
        """Approved template without variable, the only message allowed outside the window."""
        template = {"name": name, "language": {"code": TEMPLATE_LANGUAGE}}
        await self._send(phone, "template", template)


class FakeWhatsApp:
    async def send_login_code(self, phone: str, code: str) -> None:
        logger.info("fake WhatsApp to %s: login code %s", phone, code)

    async def send_text(self, phone: str, text: str) -> None:
        logger.info("fake WhatsApp to %s: %s", phone, text)

    async def send_message(self, phone: str, text: str) -> None:
        """Message of a conversation: neither the person nor the content is logged."""
        logger.info("fake WhatsApp conversation message sent")

    async def send_document(self, phone: str, name: str, content: bytes, caption: str) -> None:
        logger.info("fake WhatsApp document %s sent (%s bytes)", name, len(content))

    async def send_template(self, phone: str, name: str) -> None:
        """Approved template, the only message allowed outside the 24 h window."""
        logger.info("fake WhatsApp template %s sent", name)


def get_whatsapp() -> WhatsApp | FakeWhatsApp:
    """Fails closed: the fake writes codes to the logs, so it is refused in production."""
    settings = get_settings()
    if settings.connectors_mode == "live":
        return WhatsApp()
    if settings.app_env == "prod":
        raise MessagingUnavailable
    return FakeWhatsApp()
