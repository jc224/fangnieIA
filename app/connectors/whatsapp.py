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


def get_whatsapp() -> FakeWhatsApp:
    """Fails closed: the fake writes codes to the logs, so it is refused in production."""
    settings = get_settings()
    if settings.connectors_mode == "live" or settings.app_env == "prod":
        raise MessagingUnavailable
    return FakeWhatsApp()
