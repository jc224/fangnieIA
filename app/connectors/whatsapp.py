"""WhatsApp sending. Only the fake exists until the Meta account is connected."""

import logging

from app.config import get_settings
from app.core.errors import MessagingUnavailable

logger = logging.getLogger(__name__)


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


def get_whatsapp() -> FakeWhatsApp:
    """Fails closed: the fake writes codes to the logs, so it is refused in production."""
    settings = get_settings()
    if settings.connectors_mode == "live" or settings.app_env == "prod":
        raise MessagingUnavailable
    return FakeWhatsApp()
