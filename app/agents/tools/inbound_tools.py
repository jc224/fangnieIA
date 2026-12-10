"""Tools for received messages. They only record a result: none of them can send anything."""

import re
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.agents.base import Tool, ToolRejected
from app.core.claims import amounts
from app.schemas.social import BusinessProfile

LINK = re.compile(r"(?:https?://|www\.)\S+", re.IGNORECASE)

Intent = Literal[
    "vente",
    "rendez_vous",
    "cahier_des_charges",
    "support",
    "suivi",
    "reclamation",
    "injure",
    "spam",
    "autre",
]


class Classification(BaseModel):
    model_config = ConfigDict(extra="forbid")

    intent: Intent
    urgency: Literal["normal", "high", "critical"]
    confidence: float = Field(ge=0, le=1)


class Reply(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str = Field(min_length=1, max_length=1000)


def classer_message(saved: list[Classification]) -> Tool:
    async def run(classification: Classification) -> dict[str, Any]:
        saved.append(classification)
        return {"saved": 1}

    return Tool(
        name="classer_message",
        description="Enregistre l'intention, l'urgence et la confiance du message reçu.",
        args=Classification,
        risk="write",
        run=run,
    )


def check_reply(profile: BusinessProfile, text: str) -> None:
    """A proposed answer may only quote the amounts and links of the profile."""
    known = " ".join(profile.model_dump(exclude={"forbidden_topics"}).values())
    if amounts(text) - amounts(known):
        raise ToolRejected("La réponse contient un montant absent du profil.")
    if any(link.rstrip(".,;)") not in known for link in LINK.findall(text)):
        raise ToolRejected("La réponse contient un lien absent du profil.")


def proposer_reponse(profile: BusinessProfile, saved: list[str]) -> Tool:
    async def run(reply: Reply) -> dict[str, Any]:
        check_reply(profile, reply.text)
        saved.append(reply.text)
        return {"saved": 1}

    return Tool(
        name="proposer_reponse",
        description="Enregistre la réponse proposée, qui sera validée par un humain.",
        args=Reply,
        risk="write",
        run=run,
    )
