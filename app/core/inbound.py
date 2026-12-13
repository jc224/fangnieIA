"""Received comments and messages: Facebook pages, read from the Meta webhooks, and WhatsApp.

WhatsApp texts come from the same app webhook (object whatsapp_business_account); the
simulated reception below serves the demo.

Formats, Graph API v27.0 (documentation read on 2026-12-10):
https://developers.facebook.com/docs/graph-api/webhooks/reference/page/ (feed)
https://developers.facebook.com/docs/messenger-platform/reference/webhook-events/messages
https://developers.facebook.com/docs/messenger-platform/reference/webhook-events/message-echoes
https://developers.facebook.com/docs/whatsapp/cloud-api/webhooks/components (read on 2026-12-12)
"""

import re
import unicodedata
from collections.abc import Iterator, Sequence
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from app.core import events, followups
from app.core.queue import enqueue
from app.db import tenant_session
from app.models import SocialAccount, SocialInteraction

MAX_TEXT = 4000
LIST_LIMIT = 50
STOP = re.compile(r"\b(?:stop|arret|arretez|desabonner|desabonnez)\b")


@dataclass(frozen=True)
class Inbound:
    kind: str
    external_id: str
    author_external_id: str
    author_name: str | None
    text: str
    received_at: datetime
    post_external_id: str | None = None


def _opt_out(text: str) -> str | None:
    """Known as soon as stored, so that no answer is prepared for what came with it."""
    decomposed = unicodedata.normalize("NFD", text.lower())
    folded = "".join(char for char in decomposed if not unicodedata.combining(char))
    return "opt_out" if STOP.search(folded) else None


def _when(seconds: float) -> datetime:
    """Never in the future, so that the messaging window cannot be stretched."""
    return min(datetime.fromtimestamp(seconds, UTC), datetime.now(UTC))


def _comment(page_id: str, change: dict[str, Any]) -> Inbound | None:
    value = change["value"]
    new_comment = value.get("item") == "comment" and value.get("verb") == "add"
    # The page's own replies come back through the same webhook.
    if change.get("field") != "feed" or not new_comment or value["from"]["id"] == page_id:
        return None
    return Inbound(
        "comment",
        str(value["comment_id"]),
        str(value["from"]["id"]),
        value["from"].get("name"),
        str(value.get("message", ""))[:MAX_TEXT],
        _when(value["created_time"]),
        str(value["post_id"]) if "post_id" in value else None,
    )


def _message(page_id: str, event: dict[str, Any]) -> Inbound | None:
    message = event.get("message")
    sender = str(event["sender"]["id"])
    if message is None or message.get("is_echo") or sender == page_id:
        return None
    # Messenger timestamps are in milliseconds.
    return Inbound(
        "message",
        str(message["mid"]),
        sender,
        None,
        str(message.get("text", ""))[:MAX_TEXT],
        _when(event["timestamp"] / 1000),
    )


def parse_entry(entry: dict[str, Any]) -> Iterator[Inbound]:
    """An unexpected element is skipped: the others of the same delivery still count."""
    page_id = str(entry.get("id"))
    for parse, key in ((_comment, "changes"), (_message, "messaging")):
        for element in entry.get(key, []):
            try:
                found = parse(page_id, element)
            except (AttributeError, KeyError, TypeError, ValueError, OverflowError):
                continue
            if found is not None:
                yield found


async def _store(tenant_id: UUID, account_id: UUID | None, found: list[Inbound]) -> None:
    """Store each interaction once, then queue those that are not handled yet."""
    async with tenant_session(tenant_id) as db:
        for item in found:
            created = await db.scalar(
                insert(SocialInteraction)
                .values(
                    tenant_id=tenant_id,
                    account_id=account_id,
                    escalation_reason=_opt_out(item.text),
                    **asdict(item),
                )
                .on_conflict_do_nothing(index_elements=["tenant_id", "external_id"])
                .returning(SocialInteraction.id)
            )
            if created is not None:
                events.record(db, tenant_id, "message.received", "social_interaction", created)
                reason = "opt_out" if _opt_out(item.text) else "answered"
                await followups.cancel(db, item.author_external_id, reason)
        waiting = await db.scalars(
            select(SocialInteraction.id).where(
                SocialInteraction.external_id.in_([item.external_id for item in found]),
                SocialInteraction.status == "new",
            )
        )
        waiting_ids = waiting.all()
    for interaction_id in waiting_ids:
        await enqueue("process_interaction_task", tenant_id, interaction_id)


async def ingest(tenant_id: UUID, page_id: str, entry: dict[str, Any]) -> None:
    found = list(parse_entry(entry))
    if not found:
        return
    async with tenant_session(tenant_id) as db:
        account_id = await db.scalar(
            select(SocialAccount.id).where(
                SocialAccount.platform == "facebook", SocialAccount.external_id == page_id
            )
        )
    await _store(tenant_id, account_id, found)


def _whatsapp_message(value: dict[str, Any], message: dict[str, Any]) -> Inbound | None:
    if message["type"] != "text":
        return None
    sender = str(message["from"])
    names = {
        str(contact["wa_id"]): contact["profile"]["name"] for contact in value.get("contacts", [])
    }
    return Inbound(
        "whatsapp",
        str(message["id"]),
        sender,
        names.get(sender),
        str(message["text"]["body"])[:MAX_TEXT],
        _when(int(message["timestamp"])),
    )


def parse_whatsapp_entry(entry: dict[str, Any], phone_number_id: str) -> Iterator[Inbound]:
    """Texts sent to our number; statuses and other types are skipped, as is a bad element."""
    for change in entry.get("changes", []):
        try:
            value = change["value"]
            if change["field"] != "messages" or value["metadata"]["phone_number_id"] != (
                phone_number_id
            ):
                continue
            messages = value.get("messages", [])
        except (AttributeError, KeyError, TypeError):
            continue
        for message in messages:
            try:
                found = _whatsapp_message(value, message)
            except (AttributeError, KeyError, TypeError, ValueError, OverflowError):
                continue
            if found is not None:
                yield found


async def ingest_whatsapp(tenant_id: UUID, phone_number_id: str, entry: dict[str, Any]) -> None:
    found = list(parse_whatsapp_entry(entry, phone_number_id))
    if found:
        await _store(tenant_id, None, found)


async def receive_whatsapp(tenant_id: UUID, phone: str, name: str, text: str) -> None:
    received = Inbound(
        "whatsapp", f"whatsapp:{uuid4().hex}", phone, name, text[:MAX_TEXT], datetime.now(UTC)
    )
    await _store(tenant_id, None, [received])


async def list_interactions(tenant_id: UUID) -> Sequence[SocialInteraction]:
    query = (
        select(SocialInteraction).order_by(SocialInteraction.received_at.desc()).limit(LIST_LIMIT)
    )
    async with tenant_session(tenant_id) as db:
        return (await db.scalars(query)).all()


async def contexts(tenant_id: UUID, interaction_ids: list[UUID]) -> dict[UUID, str]:
    """What each person wrote, shown next to the answer that waits for validation."""
    if not interaction_ids:
        return {}
    query = select(SocialInteraction).where(SocialInteraction.id.in_(interaction_ids))
    async with tenant_session(tenant_id) as db:
        found = await db.scalars(query)
        return {
            item.id: f"{item.author_name} : {item.text}" if item.author_name else item.text
            for item in found
        }
