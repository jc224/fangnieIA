"""LLM prices, usage accounting and monthly budget of each tenant."""

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal
from enum import Enum
from typing import Any
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import platform_session, tenant_session
from app.models import Tenant, UsageCost

ALERT_RATIO = Decimal("0.8")
BLOCK_RATIO = Decimal("1.2")


@dataclass(frozen=True)
class Price:
    """USD per million tokens."""

    input: Decimal
    output: Decimal
    cache_write: Decimal
    cache_read: Decimal


def _price(input_: str, output: str, cache_write: str, cache_read: str) -> Price:
    return Price(Decimal(input_), Decimal(output), Decimal(cache_write), Decimal(cache_read))


# https://platform.claude.com/docs/en/about-claude/pricing (5 minute cache writes), 2026-12-09.
PRICES = {
    "claude-haiku-5-5": _price("0.10", "0.50", "0.125", "0.01"),
    "claude-sonnet-5-5": _price("2", "10", "2.50", "0.10"),
}
# Haiku 5.5 only: prompts above this size are billed at a higher rate.
LONG_PROMPT_TOKENS = 100_000
LONG_PROMPT_PRICES = {"claude-haiku-5-5": _price("0.50", "2.50", "0.625", "0.05")}


@dataclass(frozen=True)
class Usage:
    input_tokens: int
    output_tokens: int
    cache_write_tokens: int
    cache_read_tokens: int


class Level(Enum):
    NORMAL = "normal"
    DEFAULT_MODEL_ONLY = "default_model_only"
    BLOCKED = "blocked"


def cost_usd(model: str, usage: Usage) -> Decimal:
    prompt_tokens = usage.input_tokens + usage.cache_write_tokens + usage.cache_read_tokens
    price = PRICES[model]
    if prompt_tokens > LONG_PROMPT_TOKENS:
        price = LONG_PROMPT_PRICES.get(model, price)
    total = (
        usage.input_tokens * price.input
        + usage.output_tokens * price.output
        + usage.cache_write_tokens * price.cache_write
        + usage.cache_read_tokens * price.cache_read
    )
    return (total / 1_000_000).quantize(Decimal("0.000001"))


def level_for(spent: Decimal, budget: Decimal) -> Level:
    if spent >= budget * BLOCK_RATIO:
        return Level.BLOCKED
    if spent >= budget:
        return Level.DEFAULT_MODEL_ONLY
    return Level.NORMAL


def _today() -> date:
    return datetime.now(UTC).date()


async def _month_spend(db: AsyncSession, tenant_id: UUID) -> tuple[Decimal, Decimal]:
    spent = await db.scalar(
        select(func.coalesce(func.sum(UsageCost.cost_usd), 0)).where(
            UsageCost.day >= _today().replace(day=1)
        )
    )
    budget = await db.scalar(select(Tenant.llm_budget_usd).where(Tenant.id == tenant_id))
    return Decimal(spent or 0), Decimal(budget or 0)


async def budget_level(tenant_id: UUID) -> Level:
    async with tenant_session(tenant_id) as db:
        return level_for(*await _month_spend(db, tenant_id))


async def add_usage(
    db: AsyncSession, tenant_id: UUID, agent: str, model: str, cost: Decimal
) -> bool:
    """Upsert the daily total; return True when this cost crosses the alert threshold."""
    statement = insert(UsageCost).values(
        tenant_id=tenant_id, day=_today(), agent=agent, model=model, calls=1, cost_usd=cost
    )
    await db.execute(
        statement.on_conflict_do_update(
            index_elements=["tenant_id", "day", "agent", "model"],
            set_={
                "calls": UsageCost.calls + 1,
                "cost_usd": UsageCost.cost_usd + cost,
                "updated_at": func.now(),
            },
        )
    )
    spent, budget = await _month_spend(db, tenant_id)
    return spent - cost < budget * ALERT_RATIO <= spent


def _totals(rows: Iterable[UsageCost], key: str, today: date) -> list[dict[str, Any]]:
    totals: defaultdict[str, list[Decimal]] = defaultdict(lambda: [Decimal(0), Decimal(0)])
    for row in rows:
        total = totals[getattr(row, key)]
        total[0] += row.cost_usd if row.day == today else 0
        total[1] += row.cost_usd
    return [
        {"label": label, "today_usd": day, "month_usd": month}
        for label, (day, month) in sorted(totals.items())
    ]


async def report() -> list[dict[str, Any]]:
    """Cost of every tenant for the super-admin, across tenants (bypasses RLS)."""
    today = _today()
    async with platform_session() as db:
        tenants = await db.execute(
            select(Tenant.id, Tenant.name, Tenant.llm_budget_usd).order_by(Tenant.name)
        )
        usage = await db.scalars(select(UsageCost).where(UsageCost.day >= today.replace(day=1)))
        rows_by_tenant: defaultdict[UUID, list[UsageCost]] = defaultdict(list)
        for row in usage:
            rows_by_tenant[row.tenant_id].append(row)
    result = []
    for tenant in tenants:
        rows = rows_by_tenant[tenant.id]
        month = sum((row.cost_usd for row in rows), Decimal(0))
        result.append(
            {
                "tenant_id": tenant.id,
                "name": tenant.name,
                "budget_usd": tenant.llm_budget_usd,
                "today_usd": sum((r.cost_usd for r in rows if r.day == today), Decimal(0)),
                "month_usd": month,
                "alert": month >= tenant.llm_budget_usd * ALERT_RATIO,
                "by_agent": _totals(rows, "agent", today),
                "by_model": _totals(rows, "model", today),
            }
        )
    return result
