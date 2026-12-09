import logging
from datetime import UTC
from typing import Any
from uuid import UUID

from arq import cron
from arq.connections import RedisSettings

from app.config import get_settings
from app.core import approvals
from app.core.notifications import notify_owners
from app.core.webhooks import purge_webhook_payloads


async def purge_webhook_payloads_task(ctx: dict[str, Any]) -> None:
    await purge_webhook_payloads()


async def execute_approval_task(ctx: dict[str, Any], tenant_id: UUID, approval_id: UUID) -> None:
    await approvals.execute_approved(tenant_id, approval_id)


async def notify_approval_task(ctx: dict[str, Any], tenant_id: UUID, approval_id: UUID) -> None:
    request = await approvals.get_request(tenant_id, approval_id)
    link = approvals.signed_link(tenant_id, approval_id)
    await notify_owners(
        tenant_id,
        f"FANGNI AI : une action attend votre validation ({request.target_label}). {link}",
    )


async def notify_budget_alert_task(ctx: dict[str, Any], tenant_id: UUID) -> None:
    await notify_owners(
        tenant_id,
        "FANGNI AI : 80 % du plafond mensuel de l'assistant est atteint.",
        include_superadmins=True,
    )


async def sweep_approvals_task(ctx: dict[str, Any]) -> None:
    await approvals.sweep()


async def on_startup(ctx: dict[str, Any]) -> None:
    # The arq command only configures its own logger.
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s %(message)s")


class WorkerSettings:
    redis_settings = RedisSettings.from_dsn(get_settings().redis_url)
    timezone = UTC
    on_startup = on_startup
    functions = [execute_approval_task, notify_approval_task, notify_budget_alert_task]
    cron_jobs = [
        cron(purge_webhook_payloads_task, hour=3, minute=0),
        cron(sweep_approvals_task, minute=0),
    ]
