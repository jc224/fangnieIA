import logging
from datetime import UTC
from typing import Any
from uuid import UUID

from arq import cron
from arq.connections import RedisSettings

from app.agents import orchestrator, social
from app.config import get_settings
from app.core import (
    approvals,
    billing,
    followup_sending,
    payments,
    publication,
    quote_sending,  # noqa: F401  registers the executor of the quotes
    social_content,
    statistics,
    tasks,
    tiktok_publication,
)
from app.core.errors import AppError, WeekAlreadyPlanned
from app.core.notifications import notify_owners
from app.core.queue import enqueue
from app.core.retention import purge_expired_conversations
from app.core.webhooks import process_webhook_event, purge_webhook_payloads


async def purge_webhook_payloads_task(ctx: dict[str, Any]) -> None:
    await purge_webhook_payloads()


async def purge_expired_conversations_task(ctx: dict[str, Any]) -> None:
    await purge_expired_conversations()


async def process_webhook_task(ctx: dict[str, Any], event_id: UUID) -> None:
    await process_webhook_event(event_id)


async def process_interaction_task(
    ctx: dict[str, Any], tenant_id: UUID, interaction_id: UUID
) -> None:
    await orchestrator.handle(tenant_id, interaction_id)


async def notify_escalation_task(ctx: dict[str, Any], tenant_id: UUID) -> None:
    link = f"{get_settings().app_base_url}/reseaux"
    await notify_owners(tenant_id, f"Fangnie : un message reçu attend votre intervention. {link}")


async def execute_approval_task(ctx: dict[str, Any], tenant_id: UUID, approval_id: UUID) -> None:
    await approvals.execute_approved(tenant_id, approval_id)


async def notify_approval_task(ctx: dict[str, Any], tenant_id: UUID, approval_id: UUID) -> None:
    request = await approvals.get_request(tenant_id, approval_id)
    link = approvals.signed_link(tenant_id, approval_id)
    await notify_owners(
        tenant_id,
        f"Fangnie : une action attend votre validation ({request.target_label}). {link}",
    )


async def notify_budget_alert_task(ctx: dict[str, Any], tenant_id: UUID) -> None:
    await notify_owners(
        tenant_id,
        "Fangnie : 80 % du plafond mensuel de l'assistant est atteint.",
        include_superadmins=True,
    )


async def publish_due_posts_task(ctx: dict[str, Any]) -> None:
    await publication.publish_due()
    await tiktok_publication.publish_due()


async def notify_publication_failure_task(
    ctx: dict[str, Any], tenant_id: UUID, post_id: UUID
) -> None:
    link = f"{get_settings().app_base_url}/reseaux"
    await notify_owners(
        tenant_id,
        f"Fangnie : une publication a échoué. Vérifiez le réseau avant de la renvoyer : {link}",
    )


async def prepare_follow_ups_task(ctx: dict[str, Any]) -> None:
    await followup_sending.prepare_due()


async def collect_statistics_task(ctx: dict[str, Any]) -> None:
    await statistics.collect()


async def reconcile_payments_task(ctx: dict[str, Any]) -> None:
    await payments.reconcile()


async def remind_tasks_task(ctx: dict[str, Any]) -> None:
    await tasks.remind_due()


async def bill_subscriptions_task(ctx: dict[str, Any]) -> None:
    await billing.run_daily()


async def sweep_approvals_task(ctx: dict[str, Any]) -> None:
    await approvals.sweep()


async def plan_weeks_task(ctx: dict[str, Any]) -> None:
    for tenant_id in await social_content.tenants_to_plan():
        await enqueue("generate_week_task", tenant_id)


async def generate_week_task(ctx: dict[str, Any], tenant_id: UUID) -> None:
    try:
        await social.generate_week(tenant_id, "social.week.cron")
    except WeekAlreadyPlanned:
        return
    except AppError as failure:
        await notify_owners(
            tenant_id, f"Fangnie : semaine éditoriale non générée. {failure.detail}"
        )
        return
    await notify_owners(tenant_id, "Fangnie : vos brouillons de la semaine sont prêts.")


async def on_startup(ctx: dict[str, Any]) -> None:
    # The arq command only configures its own logger.
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s %(message)s")


class WorkerSettings:
    redis_settings = RedisSettings.from_dsn(get_settings().redis_url)
    timezone = UTC
    # A video upload over a slow link outlasts the 5 minutes of arq.
    job_timeout = 900
    on_startup = on_startup
    functions = [
        execute_approval_task,
        generate_week_task,
        notify_approval_task,
        notify_budget_alert_task,
        notify_escalation_task,
        notify_publication_failure_task,
        process_interaction_task,
        process_webhook_task,
    ]
    cron_jobs = [
        cron(collect_statistics_task, hour=2, minute=0),
        cron(purge_webhook_payloads_task, hour=3, minute=0),
        cron(purge_expired_conversations_task, hour=3, minute=30),
        cron(bill_subscriptions_task, hour=6, minute=0),
        cron(sweep_approvals_task, minute=0),
        cron(remind_tasks_task, minute=set(range(0, 60, 5))),
        cron(reconcile_payments_task, minute=set(range(0, 60, 5))),
        cron(publish_due_posts_task, minute=set(range(0, 60, 5))),
        cron(prepare_follow_ups_task, minute=set(range(0, 60, 5))),
        # Sunday 18:00 in Conakry, which is UTC.
        cron(plan_weeks_task, weekday="sun", hour=18, minute=0),
    ]
