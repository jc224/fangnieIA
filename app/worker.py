from datetime import UTC
from typing import Any

from arq import cron
from arq.connections import RedisSettings

from app.config import get_settings
from app.core.webhooks import purge_webhook_payloads


async def purge_webhook_payloads_task(ctx: dict[str, Any]) -> None:
    await purge_webhook_payloads()


class WorkerSettings:
    redis_settings = RedisSettings.from_dsn(get_settings().redis_url)
    timezone = UTC
    cron_jobs = [cron(purge_webhook_payloads_task, hour=3, minute=0)]
