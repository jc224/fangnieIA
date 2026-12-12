"""Tools of the manager's chat: reading and noting tasks. None of them can act outside."""

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from app.agents.base import Tool, ToolRejected
from app.core import dashboard, followups, leads, tasks
from app.core.claims import prices
from app.schemas.dashboard import ChatReply, DueAt, Period, TaskTitle

PROSPECT_LIMIT = 20


class KpiQuery(BaseModel):
    model_config = ConfigDict(extra="forbid")

    days: Period


class NoArguments(BaseModel):
    model_config = ConfigDict(extra="forbid")


class NewTask(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: TaskTitle
    due_at: DueAt | None


def consulter_indicateurs(tenant_id: UUID, amounts: set[int]) -> Tool:
    async def run(query: KpiQuery) -> dict[str, Any]:
        found = await dashboard.kpis(tenant_id, query.days)
        amounts.add(found.revenue_gnf)
        return found.model_dump()

    return Tool(
        name="consulter_indicateurs",
        description=(
            "Donne les indicateurs des 7, 30 ou 90 derniers jours : conversations, prospects, "
            "conversion, chiffre d'affaires encaissé et intentions des messages."
        ),
        args=KpiQuery,
        risk="read",
        run=run,
    )


def _day(value: datetime) -> str:
    return value.date().isoformat()


def lister_prospects(tenant_id: UUID, amounts: set[int]) -> Tool:
    async def run(_: NoArguments) -> dict[str, Any]:
        rows = await leads.list_leads(tenant_id)
        sequences = await followups.latest(tenant_id)
        found = []
        for lead, contact, _text, score in rows[:PROSPECT_LIMIT]:
            if lead.budget_gnf is not None:
                amounts.add(lead.budget_gnf)
            found.append(
                {
                    "name": contact.name,
                    "stage": lead.stage,
                    "score": score.value,
                    "temperature": score.temperature,
                    "need": lead.need,
                    "budget_gnf": lead.budget_gnf,
                    "last_activity": _day(lead.last_activity_at),
                    "follow_ups": [
                        {"step": one.step, "status": one.status, "due": _day(one.due_at)}
                        for one in sequences.get(lead.id, [])
                    ],
                }
            )
        return {"prospects": found}

    return Tool(
        name="lister_prospects",
        description="Liste les prospects, les mieux notés d'abord, avec étape et relances.",
        args=NoArguments,
        risk="read",
        run=run,
    )


def creer_tache(tenant_id: UUID) -> Tool:
    async def run(task: NewTask) -> dict[str, Any]:
        await tasks.create(tenant_id, task.title, task.due_at, "agent")
        return {"saved": 1}

    return Tool(
        name="creer_tache",
        description="Note une tâche dans l'écran Suivi. N'envoie rien à personne.",
        args=NewTask,
        risk="write",
        run=run,
    )


def repondre(amounts: set[int], saved: list[ChatReply]) -> Tool:
    async def run(reply: ChatReply) -> dict[str, Any]:
        if prices(reply.text) - amounts:
            raise ToolRejected("La réponse contient un montant qu'aucun outil n'a donné.")
        saved.append(reply)
        return {"saved": 1}

    return Tool(
        name="repondre",
        description="Donne la réponse au gérant. Termine la tâche.",
        args=ChatReply,
        risk="write",
        run=run,
    )
