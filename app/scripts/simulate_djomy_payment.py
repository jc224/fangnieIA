"""Pay a link of the fake Djomy, then send the signed notification to the running API.

uv run python -m app.scripts.simulate_djomy_payment FAKE-0123456789ab orange_money

DJOMY_SECRET must hold any value, the same for the API and for this script.
"""

import asyncio
import json
import sys
from uuid import uuid4

import httpx

from app.config import get_settings
from app.connectors.djomy import METHOD_CODES, FakeDjomy, sign_webhook


async def simulate(reference: str, method: str) -> None:
    settings = get_settings()
    if settings.app_env == "prod" or settings.connectors_mode != "fake":
        raise SystemExit("Only with CONNECTORS_MODE=fake, outside production.")
    if not settings.djomy_secret:
        raise SystemExit("Set DJOMY_SECRET to any value first.")
    payment = await FakeDjomy().pay(reference, method)
    body = json.dumps(
        {
            "eventType": "payment.success",
            "eventId": str(uuid4()),
            "data": {"payment": payment},
            "paymentLinkReference": reference,
        }
    ).encode()
    headers = {"X-Webhook-Signature": sign_webhook(body, settings.djomy_secret)}
    async with httpx.AsyncClient() as client:
        url = f"{settings.api_base_url}/webhooks/djomy"
        (await client.post(url, content=body, headers=headers)).raise_for_status()


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[2] not in METHOD_CODES:
        raise SystemExit(__doc__)
    asyncio.run(simulate(sys.argv[1], sys.argv[2]))
    print("Payment notified; the worker processes it.")
