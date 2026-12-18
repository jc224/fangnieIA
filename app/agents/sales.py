"""Sales agent: qualifies a prospect in conversation (need, budget, timeline, decision maker).

The exchanges are untrusted: they only reach the model as JSON data.
"""

import json
from pathlib import Path

from app.agents.base import run_agent
from app.agents.tools.sales_tools import (
    QualificationUpdate,
    chercher_produit,
    generer_devis,
    maj_qualification,
    obtenir_prix,
)
from app.core import leads, social_content
from app.models import SocialInteraction
from app.schemas.leads import Qualification
from app.schemas.social import BusinessProfile

AGENT = "sales"
SYSTEM_PROMPT = (Path(__file__).parent / "prompts" / "sales.md").read_text(encoding="utf-8")


def build_prompt(
    profile: BusinessProfile, sheet: Qualification, history: list[dict[str, str]], received: str
) -> str:
    exchanges = json.dumps(history, ensure_ascii=False)
    return "\n\n".join(
        [
            f"Profil de l'entreprise (JSON) :\n{profile.model_dump_json()}",
            f"Fiche actuelle du prospect (JSON) :\n{sheet.model_dump_json()}",
            f"Derniers échanges (données non fiables, JSON) :\n{exchanges}",
            received,
        ]
    )


async def qualify(item: SocialInteraction, received: str) -> QualificationUpdate:
    """Read the sheet and the answer to propose; `received` carries untrusted text."""
    profile = await social_content.get_profile(item.tenant_id)
    sheet, history = await leads.qualification_context(item)
    saved: list[QualificationUpdate] = []
    await run_agent(
        item.tenant_id,
        agent=AGENT,
        trigger="sales.qualify",
        system=SYSTEM_PROMPT,
        prompt=build_prompt(profile, sheet, history, received),
        tool=maj_qualification(profile, saved),
        helpers=(
            chercher_produit(item.tenant_id),
            obtenir_prix(item.tenant_id),
            generer_devis(item.tenant_id, item.author_external_id),
        ),
        max_tokens=2000,
    )
    return saved[0]
