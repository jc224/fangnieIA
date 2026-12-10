"""Webhooks of the Meta app: check the signature, store, answer; the worker does the rest."""

import json

from fastapi import APIRouter, Request, Response
from fastapi.responses import PlainTextResponse

from app.config import get_settings
from app.core import security, webhooks
from app.core.errors import Forbidden, InvalidWebhook

router = APIRouter(prefix="/webhooks/meta")


@router.get("", response_class=PlainTextResponse)
async def verify_subscription(request: Request) -> str:
    params = request.query_params
    expected = get_settings().meta_webhook_verify_token
    token_matches = security.matches(params.get("hub.verify_token", ""), expected)
    if params.get("hub.mode") != "subscribe" or not expected or not token_matches:
        raise Forbidden
    return params.get("hub.challenge", "")


@router.post("")
async def receive_events(request: Request) -> Response:
    body = await request.body()
    signature = request.headers.get("X-Hub-Signature-256", "")
    if not security.valid_meta_signature(body, signature, get_settings().meta_app_secret):
        raise Forbidden
    try:
        notification = json.loads(body)
        kind, entries = notification["object"], list(notification["entry"])
    except (ValueError, KeyError, TypeError) as failure:
        raise InvalidWebhook from failure
    await webhooks.receive_meta_entries(kind, entries)
    return Response(status_code=200)
