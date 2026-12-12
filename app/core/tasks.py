"""Tasks of the manager and the reminder sent when one is due."""

from collections.abc import Sequence
from datetime import datetime
from typing import Literal
from uuid import UUID

from sqlalchemy import func, select, update

from app.config import get_settings
from app.core import events
from app.core.errors import TaskNotFound
from app.core.notifications import notify_owners
from app.db import global_session, tenant_session
from app.models import Task, Tenant

LIST_LIMIT = 100


async def create(
    tenant_id: UUID, title: str, due_at: datetime | None, created_by: Literal["agent", "user"]
) -> Task:
    task = Task(tenant_id=tenant_id, title=title, due_at=due_at, created_by=created_by)
    async with tenant_session(tenant_id) as db:
        db.add(task)
        await db.flush()
        events.record(db, tenant_id, "task.created", "task", task.id)
        await db.refresh(task)
    return task


async def list_tasks(tenant_id: UUID) -> Sequence[Task]:
    """Open tasks first, the most urgent on top."""
    query = (
        select(Task)
        .order_by(
            Task.done_at.desc().nulls_first(), Task.due_at.asc().nulls_last(), Task.created_at
        )
        .limit(LIST_LIMIT)
    )
    async with tenant_session(tenant_id) as db:
        return (await db.scalars(query)).all()


async def complete(tenant_id: UUID, task_id: UUID) -> None:
    async with tenant_session(tenant_id) as db:
        task = await db.get(Task, task_id, with_for_update=True)
        if task is None:
            raise TaskNotFound
        if task.done_at is None:
            task.done_at = func.now()
            events.record(db, tenant_id, "task.done", "task", task_id)


async def _remind_tenant(tenant_id: UUID) -> None:
    async with tenant_session(tenant_id) as db:
        due = await db.scalars(
            update(Task)
            .where(Task.due_at <= func.now(), Task.done_at.is_(None), Task.reminded_at.is_(None))
            .values(reminded_at=func.now())
            .returning(Task.id)
        )
        count = len(due.all())
    if count:
        link = f"{get_settings().app_base_url}/suivi"
        await notify_owners(tenant_id, f"Fangnie : {count} tâche(s) à faire maintenant. {link}")


async def remind_due() -> None:
    """Each task is reminded once, one tenant at a time under RLS."""
    async with global_session() as db:
        tenant_ids = (await db.scalars(select(Tenant.id))).all()
    for tenant_id in tenant_ids:
        await _remind_tenant(tenant_id)
