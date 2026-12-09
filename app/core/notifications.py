from uuid import UUID

from sqlalchemy import ColumnElement, or_, select

from app.connectors.whatsapp import get_whatsapp
from app.db import global_session
from app.models import AppUser, Membership


async def notify_owners(tenant_id: UUID, text: str, *, include_superadmins: bool = False) -> None:
    owners = select(Membership.user_id).where(
        Membership.tenant_id == tenant_id, Membership.role == "owner"
    )
    recipients: ColumnElement[bool] = AppUser.id.in_(owners)
    if include_superadmins:
        recipients = or_(recipients, AppUser.is_superadmin)
    async with global_session() as db:
        phones = (await db.scalars(select(AppUser.phone).where(recipients))).all()
    whatsapp = get_whatsapp()
    for phone in phones:
        await whatsapp.send_text(phone, text)
