from arq import create_pool
from arq.connections import RedisSettings

from app.config import get_settings


async def enqueue(task: str, *args: object) -> None:
    pool = await create_pool(RedisSettings.from_dsn(get_settings().redis_url))
    try:
        await pool.enqueue_job(task, *args)
    finally:
        await pool.aclose()
