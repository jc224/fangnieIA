"""Tool of the sales agent. It records a qualification and a draft: it sends nothing."""

from typing import Any

from pydantic import Field

from app.agents.base import Tool
from app.agents.tools.inbound_tools import check_reply
from app.schemas.leads import Qualification
from app.schemas.social import BusinessProfile


class QualificationUpdate(Qualification):
    reply: str = Field(min_length=1, max_length=1000)


def maj_qualification(profile: BusinessProfile, saved: list[QualificationUpdate]) -> Tool:
    async def run(update: QualificationUpdate) -> dict[str, Any]:
        check_reply(profile, update.reply)
        saved.append(update)
        return {"saved": 1}

    return Tool(
        name="maj_qualification",
        description=(
            "Enregistre ce que le prospect a dit de son projet et la réponse proposée, "
            "qui sera validée par un humain."
        ),
        args=QualificationUpdate,
        risk="write",
        run=run,
    )
