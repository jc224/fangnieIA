from fastapi import APIRouter, Depends

from app.core import costs
from app.deps import require_superadmin
from app.schemas.costs import TenantCost

router = APIRouter(prefix="/admin", dependencies=[Depends(require_superadmin)])


@router.get("/costs")
async def read_costs() -> list[TenantCost]:
    return [TenantCost.model_validate(tenant) for tenant in await costs.report()]
