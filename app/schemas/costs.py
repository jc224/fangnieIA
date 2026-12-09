from uuid import UUID

from pydantic import BaseModel


class CostLine(BaseModel):
    label: str
    today_usd: float
    month_usd: float


class TenantCost(BaseModel):
    tenant_id: UUID
    name: str
    budget_usd: float
    today_usd: float
    month_usd: float
    alert: bool
    by_agent: list[CostLine]
    by_model: list[CostLine]
