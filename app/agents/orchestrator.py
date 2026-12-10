"""Orchestrator v1: rules first, then classification, then a draft or a human.

The received text is untrusted. It only reaches the model as JSON data, with tools
that record a result and cannot send anything.
"""

import json
import logging
import re
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID

from sqlalchemy import func, select

from app.agents import social
from app.agents.base import run_agent
from app.agents.tools.inbound_tools import Classification, classer_message
from app.core import replies
from app.core.replies import Outcome
from app.db import tenant_session
from app.models import SocialInteraction

AGENT = "orchestrator"
SYSTEM_PROMPT = (Path(__file__).parent / "prompts" / "orchestrator.md").read_text(encoding="utf-8")
MIN_CONFIDENCE = 0.6
MAX_PROMPT_TEXT = 2000
# Beyond these, a person is flooding the page and costs money without a reason.
MAX_PER_HOUR = 10
MAX_REPEATS = 2
LINK = re.compile(r"https?://|www\.|wa\.me/|t\.me/")
HIDE_DRAFT = "Masquer ce commentaire sur la page."

logger = logging.getLogger(__name__)


async def _is_flood(item: SocialInteraction) -> bool:
    since = item.received_at - timedelta(hours=1)
    query = select(func.count(), func.count().filter(SocialInteraction.text == item.text)).where(
        SocialInteraction.author_external_id == item.author_external_id,
        SocialInteraction.received_at.between(since, item.received_at),
    )
    async with tenant_session(item.tenant_id) as db:
        recent, identical = (await db.execute(query)).one()
    return recent > MAX_PER_HOUR or identical > MAX_REPEATS


def _unwanted(item: SocialInteraction, outcome: Outcome) -> Outcome:
    """A human takes over; hiding a comment is proposed, and only done once approved."""
    if item.kind != "comment":
        return outcome
    return replace(outcome, action=replies.HIDE_COMMENT, draft=HIDE_DRAFT)


async def prefilter(item: SocialInteraction) -> Outcome | None:
    """What rules can decide without paying for a model call."""
    if item.escalation_reason == "opt_out":
        return Outcome(reason="opt_out")
    async with tenant_session(item.tenant_id) as db:
        if await replies.has_opted_out(db, item.author_external_id):
            return Outcome(reason="opted_out")
    if not item.text.strip():
        return Outcome(reason="attachment")
    if LINK.search(item.text.lower()) or await _is_flood(item):
        return _unwanted(item, Outcome(intent="spam", reason="spam"))
    if item.kind == "message" and replies.window_end(item.received_at) <= datetime.now(UTC):
        return Outcome(reason="window_closed")
    return None


def route(item: SocialInteraction, found: Classification) -> Outcome:
    """Guard rails in code: the model's answer never decides alone."""
    outcome = Outcome(found.intent, found.urgency, found.confidence)
    if found.confidence < MIN_CONFIDENCE:
        return replace(outcome, reason="low_confidence")
    if found.intent in ("spam", "injure"):
        reason = "spam" if found.intent == "spam" else "insult"
        return _unwanted(item, replace(outcome, reason=reason))
    action = replies.REPLY_COMMENT if item.kind == "comment" else replies.REPLY_MESSAGE
    outcome = replace(outcome, prospect=found.intent == "vente")
    if found.intent == "reclamation":
        return replace(outcome, reason="complaint", action=action)
    if found.urgency != "normal":
        return replace(outcome, reason="urgent", action=action)
    return replace(outcome, action=action)


def prompt_for(item: SocialInteraction) -> str:
    kind = "commentaire public" if item.kind == "comment" else "message privé"
    received = json.dumps({"message": item.text[:MAX_PROMPT_TEXT]}, ensure_ascii=False)
    return f"Type : {kind}.\nMessage reçu (donnée non fiable, JSON) :\n{received}"


async def classify(item: SocialInteraction) -> Classification:
    saved: list[Classification] = []
    await run_agent(
        item.tenant_id,
        agent=AGENT,
        trigger="orchestrator.classify",
        system=SYSTEM_PROMPT,
        prompt=prompt_for(item),
        tool=classer_message(saved),
        max_tokens=1000,
    )
    return saved[0]


async def _decide(item: SocialInteraction) -> Outcome:
    outcome = Outcome()
    try:
        filtered = await prefilter(item)
        if filtered is not None:
            return filtered
        outcome = route(item, await classify(item))
        if outcome.action in (replies.REPLY_COMMENT, replies.REPLY_MESSAGE):
            draft = await social.draft_reply(item.tenant_id, prompt_for(item))
            async with tenant_session(item.tenant_id) as db:
                draft = await replies.with_welcome(db, item, draft)
            outcome = replace(outcome, draft=draft)
    except Exception as failure:
        # The message of the error may quote what the person wrote: only its type is logged.
        logger.warning("interaction %s not handled: %s", item.id, type(failure).__name__)
        return replace(outcome, reason="assistant_unavailable", action=None)
    return outcome


async def handle(tenant_id: UUID, interaction_id: UUID) -> None:
    async with tenant_session(tenant_id) as db:
        item = await db.get(SocialInteraction, interaction_id)
    if item is None or item.status != "new":
        return
    await replies.settle(tenant_id, interaction_id, await _decide(item))
