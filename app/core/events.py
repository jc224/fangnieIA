from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Event


def record(
    db: AsyncSession,
    tenant_id: UUID,
    event_type: str,
    entity_type: str,
    entity_id: UUID | None = None,
    payload: dict[str, Any] | None = None,
) -> None:
    """Add the event to the caller's transaction, so that it commits with the change."""
    db.add(
        Event(
            tenant_id=tenant_id,
            type=event_type,
            entity_type=entity_type,
            entity_id=entity_id,
            payload=payload or {},
        )
    )
