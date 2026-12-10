"""Djomy payment links and signed webhooks, API v1.0.

Read on 2026-12-10: https://developers.djomy.africa/documentation/openapi-partner.json

Only payment links are used: the payer chooses and confirms on the Djomy page.
TODO(djomy-doc): only the sandbox base URL is published; get the production one.
TODO(djomy-doc): the documentation says the "payload" is signed; the raw body is assumed.
Check both with a real sandbox notification once the merchant account is open.
"""

import hashlib
import hmac
import json
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any, Protocol
from uuid import uuid4

import httpx

from app.config import get_settings
from app.connectors.base import TIMEOUT_SECONDS, require_settings
from app.core.errors import ConnectorUnavailable, PaymentProviderFailed
from app.core.security import get_redis

COUNTRY = "GN"
METHOD_CODES = {"orange_money": "OM", "mtn_momo": "MOMO", "paycard": "PAYCARD"}
METHODS = {code: method for method, code in METHOD_CODES.items()}
FAKE_PAGE_URL = "https://paiement.fake-djomy.invalid"
FAKE_RETENTION = timedelta(days=30)


@dataclass(frozen=True)
class LinkRequest:
    amount_gnf: int
    name: str
    merchant_reference: str
    expires_at: datetime
    methods: list[str]


@dataclass(frozen=True)
class PaymentLink:
    reference: str
    url: str


@dataclass(frozen=True)
class ReceivedPayment:
    """A payment that Djomy reports on one of our links."""

    transaction_id: str
    status: str
    amount: Decimal
    currency: str
    # None for a method we do not offer.
    method: str | None


class PaymentProvider(Protocol):
    async def create_link(self, request: LinkRequest) -> PaymentLink: ...

    async def link_payments(self, reference: str) -> list[ReceivedPayment]:
        """Asked to the provider itself: the only proof that money was received."""
        ...


def _hmac(secret: str, message: bytes) -> str:
    return hmac.new(secret.encode(), message, hashlib.sha256).hexdigest()


def sign_webhook(body: bytes, secret: str) -> str:
    return f"v1:{_hmac(secret, body)}"


def valid_signature(body: bytes, header: str, secret: str) -> bool:
    """X-Webhook-Signature; refused while the secret is not configured."""
    expected = sign_webhook(body, secret)
    return bool(secret) and hmac.compare_digest(header.encode(), expected.encode())


def _received(payment: dict[str, Any]) -> ReceivedPayment:
    return ReceivedPayment(
        transaction_id=str(payment["transactionId"]),
        status=str(payment["status"]),
        amount=Decimal(str(payment["paidAmount"])),
        currency=str(payment["currency"]),
        method=METHODS.get(str(payment.get("paymentMethod"))),
    )


class Djomy:
    def __init__(self) -> None:
        settings = get_settings()
        require_settings(settings.djomy_api_key, settings.djomy_secret, settings.djomy_base_url)
        self.base_url = settings.djomy_base_url.rstrip("/")
        signature = _hmac(settings.djomy_secret, settings.djomy_api_key.encode())
        self.api_key = f"{settings.djomy_api_key}:{signature}"

    async def _send(
        self, client: httpx.AsyncClient, method: str, path: str, **options: Any
    ) -> dict[str, Any]:
        response = await client.request(method, f"{self.base_url}{path}", **options)
        data = response.json()["data"]
        if response.is_error or not isinstance(data, dict):
            raise PaymentProviderFailed
        return data

    async def _call(self, method: str, path: str, body: Any = None) -> dict[str, Any]:
        """One token per call: calls are rare and a token only lasts an hour.

        The errors never carry the URL or the body, which may hold secrets.
        """
        headers = {"X-API-KEY": self.api_key}
        try:
            async with httpx.AsyncClient(timeout=TIMEOUT_SECONDS) as client:
                token = await self._send(client, "POST", "/v1/auth", headers=headers, json={})
                headers["Authorization"] = f"Bearer {token['accessToken']}"
                return await self._send(client, method, path, headers=headers, json=body)
        except (httpx.HTTPError, ValueError, KeyError, TypeError) as failure:
            raise PaymentProviderFailed from failure

    async def create_link(self, request: LinkRequest) -> PaymentLink:
        body = {
            "countryCode": COUNTRY,
            "amountToPay": request.amount_gnf,
            "linkName": request.name,
            "description": request.name,
            "usageType": "UNIQUE",
            "merchantReference": request.merchant_reference,
            "expiresAt": request.expires_at.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "allowedPaymentMethods": [METHOD_CODES[method] for method in request.methods],
        }
        data = await self._call("POST", "/v1/links", body)
        try:
            return PaymentLink(str(data["paymentLinkReference"]), str(data["paymentPageUrl"]))
        except KeyError as failure:
            raise PaymentProviderFailed from failure

    async def link_payments(self, reference: str) -> list[ReceivedPayment]:
        data = await self._call("GET", f"/v1/links/{reference}")
        try:
            return [_received(payment) for payment in data.get("payments") or []]
        except (KeyError, TypeError, ArithmeticError) as failure:
            raise PaymentProviderFailed from failure


class FakeDjomy:
    """Kept in Redis, so that the API, the worker and the simulation script agree."""

    @staticmethod
    def _key(reference: str) -> str:
        return f"fake_djomy:{reference}"

    async def _save(self, reference: str, link: dict[str, Any]) -> None:
        redis = get_redis(get_settings().redis_url)
        await redis.set(self._key(reference), json.dumps(link), ex=FAKE_RETENTION)

    async def _read(self, reference: str) -> dict[str, Any] | None:
        raw = await get_redis(get_settings().redis_url).get(self._key(reference))
        return json.loads(raw) if raw else None

    async def create_link(self, request: LinkRequest) -> PaymentLink:
        reference = f"FAKE-{uuid4().hex[:12]}"
        await self._save(reference, {"amount": request.amount_gnf, "payments": []})
        return PaymentLink(reference, f"{FAKE_PAGE_URL}/{reference}")

    async def link_payments(self, reference: str) -> list[ReceivedPayment]:
        link = await self._read(reference)
        return [_received(payment) for payment in link["payments"]] if link else []

    async def pay(self, reference: str, method: str) -> dict[str, Any]:
        """What the payer does on the Djomy page; return the record of the payment."""
        link = await self._read(reference)
        if link is None:
            raise LookupError(f"unknown link {reference}")
        payment = {
            "transactionId": str(uuid4()),
            "status": "SUCCESS",
            "paidAmount": link["amount"],
            "currency": "GNF",
            "paymentMethod": METHOD_CODES[method],
        }
        await self._save(reference, link | {"payments": [payment]})
        return payment


def get_djomy() -> PaymentProvider:
    """Fails closed: production never uses the fake, which invents payments."""
    settings = get_settings()
    if settings.connectors_mode == "live":
        return Djomy()
    if settings.app_env == "prod":
        raise ConnectorUnavailable
    return FakeDjomy()
