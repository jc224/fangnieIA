from fastapi import APIRouter

from app.agents import assistant
from app.api.v1.social import Owner
from app.core import dashboard
from app.deps import Authenticated
from app.schemas.dashboard import ActivityOut, ChatReply, ChatRequest, Kpis, Period

router = APIRouter()


@router.get("/dashboard/kpis")
async def read_kpis(user: Owner, days: Period = Period.MONTH) -> Kpis:
    return await dashboard.kpis(user.identity.tenant_id, days)


@router.get("/dashboard/activity")
async def read_activity(user: Authenticated) -> list[ActivityOut]:
    return await dashboard.activity(user.identity.tenant_id)


@router.post("/chat")
async def chat(request: ChatRequest, user: Authenticated) -> ChatReply:
    return await assistant.answer(
        user.identity.tenant_id, request.messages, owner=user.identity.role == "owner"
    )
