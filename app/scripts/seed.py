"""Demo data for local development. Safe to run twice."""

import asyncio
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.db import tenant_session
from app.models import ApprovalRequest, AppUser, Membership, Tenant

TENANT_SLUG = "jeunescodeurs"

BUSINESS_PROFILE = {
    "activity": "Agence digitale : sites web, applications mobiles et FANGNI AI",
    "tone": "Chaleureux et professionnel",
    "objectives": "Faire connaître FANGNI AI aux commerces de Conakry et obtenir des démos",
    "offer": "Abonnement Pro à 350 000 GNF par mois, démo gratuite sur demande",
}

PENDING_APPROVALS = [
    {
        "agent": "sales",
        "action_type": "send_follow_up",
        "target_label": "Aïssatou Bah",
        "draft": (
            "Bonjour Mme Bah, c'est l'équipe JeunesCodeurs. Suite à votre message sur Facebook, "
            "souhaitez-vous qu'on vous présente l'application de commande pour Restaurant "
            "Le Fouta ? Je peux passer jeudi."
        ),
    },
    {
        "agent": "social",
        "action_type": "publish_tiktok",
        "target_label": "Page FANGNI AI",
        "draft": (
            "Nouveau : parlez à FANGNI AI en soussou ! L'assistant vocal comprend vos clients, "
            "même ceux qui préfèrent ne pas écrire.\n#Guinée #Conakry #FANGNIAI"
        ),
    },
]


async def _add_member(db: AsyncSession, tenant_id: UUID, name: str, phone: str, role: str) -> None:
    user = await db.scalar(select(AppUser).where(AppUser.phone == phone))
    if user is None:
        user = AppUser(name=name, phone=phone, is_superadmin=role == "owner")
        db.add(user)
        await db.flush()
    db.add(Membership(tenant_id=tenant_id, user_id=user.id, role=role))


async def seed() -> bool:
    """One transaction, so that a failed run leaves nothing half created."""
    settings = get_settings()
    if settings.app_env == "prod":
        raise RuntimeError("demo data must not be created in production")
    tenant_id = uuid4()
    async with tenant_session(tenant_id) as db:
        if await db.scalar(select(Tenant.id).where(Tenant.slug == TENANT_SLUG)):
            return False
        db.add(
            Tenant(
                id=tenant_id,
                name="JeunesCodeurs",
                slug=TENANT_SLUG,
                plan="pro",
                business_profile=BUSINESS_PROFILE,
            )
        )
        await db.flush()
        await _add_member(db, tenant_id, "Ygf", settings.seed_owner_phone, "owner")
        await _add_member(db, tenant_id, "Collaborateur", settings.seed_member_phone, "member")
        db.add_all(ApprovalRequest(tenant_id=tenant_id, **values) for values in PENDING_APPROVALS)
    return True


def main() -> None:
    created = asyncio.run(seed())
    print("Demo data created." if created else "Demo data already present.")


if __name__ == "__main__":
    main()
