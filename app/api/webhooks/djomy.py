"""Djomy notifications: check the signature, store, answer; the worker does the rest."""

import json

from fastapi import APIRouter, Request, Response

from app.config import get_settings
from app.connectors.djomy import valid_signature
from app.core import webhooks
from app.core.errors import Forbidden, InvalidWebhook

router = APIRouter(prefix="/webhooks/djomy")


@router.post("")
async def receive_event(request: Request) -> Response:
    body = await request.body()
    signature = request.headers.get("X-Webhook-Signature", "")
    if not valid_signature(body, signature, get_settings().djomy_secret):
        raise Forbidden
    try:
        event = json.loads(body)
        event_id, _ = str(event["eventId"]), str(event["eventType"])
    except (ValueError, KeyError, TypeError) as failure:
        raise InvalidWebhook from failure
    await webhooks.receive_djomy_event(event_id, event)
    return Response(status_code=200)
