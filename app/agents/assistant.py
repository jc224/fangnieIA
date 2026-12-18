"""Chat of the manager with the orchestrator: it reads figures and notes tasks, nothing else."""

import json
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID

from app.agents.base import Tool, run_agent
from app.agents.tools.chat_tools import (
    consulter_indicateurs,
    creer_tache,
    lister_prospects,
    repondre,
)
from app.core.claims import prices
from app.schemas.dashboard import ChatMessage, ChatReply

AGENT = "orchestrator"
SYSTEM_PROMPT = (Path(__file__).parent / "prompts" / "assistant.md").read_text(encoding="utf-8")


def build_prompt(messages: list[ChatMessage]) -> str:
    exchanges = json.dumps([one.model_dump() for one in messages], ensure_ascii=False)
    now = datetime.now(UTC).strftime("%A %Y-%m-%d %H:%M")
    return f"Date à Conakry : {now}.\nÉchanges, le dernier est à traiter (JSON) :\n{exchanges}"


async def answer(tenant_id: UUID, messages: list[ChatMessage], *, owner: bool) -> ChatReply:
    """Figures and tasks belong to the owner: a member only reads the prospects."""
    # Only the amounts written by the person or returned by a tool may be repeated.
    amounts = {amount for one in messages for amount in prices(one.text)}
    helpers: tuple[Tool, ...] = (lister_prospects(tenant_id, amounts),)
    if owner:
        helpers += (consulter_indicateurs(tenant_id, amounts), creer_tache(tenant_id))
    saved: list[ChatReply] = []
    await run_agent(
        tenant_id,
        agent=AGENT,
        trigger="chat.reply",
        system=SYSTEM_PROMPT,
        prompt=build_prompt(messages),
        tool=repondre(amounts, saved),
        helpers=helpers,
        max_tokens=2000,
    )
    return saved[0]
