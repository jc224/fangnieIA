from uuid import UUID

from fastapi import APIRouter

from app.api.v1.social import Owner
from app.core import tasks
from app.schemas.dashboard import TaskIn, TaskOut

router = APIRouter(prefix="/tasks")


@router.get("")
async def list_tasks(user: Owner) -> list[TaskOut]:
    found = await tasks.list_tasks(user.identity.tenant_id)
    return [TaskOut.model_validate(task) for task in found]


@router.post("")
async def create_task(values: TaskIn, user: Owner) -> TaskOut:
    task = await tasks.create(user.identity.tenant_id, values.title, values.due_at, "user")
    return TaskOut.model_validate(task)


@router.post("/{task_id}/done", status_code=204)
async def complete_task(task_id: UUID, user: Owner) -> None:
    await tasks.complete(user.identity.tenant_id, task_id)
