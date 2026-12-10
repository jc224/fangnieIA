"""Demo data for local development. Safe to run twice."""

import asyncio
from uuid import UUID, uuid4

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings, get_settings
from app.db import global_session, tenant_session
from app.models import ApprovalRequest, AppUser, Membership, Product, Tenant

TENANT_SLUG = "jeunescodeurs"

BUSINESS_PROFILE = {
    "activity": "Agence digitale : sites web, applications mobiles et Fangnie",
    "tone": "Chaleureux et professionnel",
    "objectives": "Faire connaître Fangnie aux commerces de Conakry et obtenir des démos",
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
]


QUOTE_SETTINGS = {
    "issuer_name": "JeunesCodeurs",
    "issuer_address": "Lambanyi, Conakry",
    "validity_days": 15,
    "deposit_percent": 50,
}

# Test catalog: the prices are fictitious, to be replaced by the owner before any real quote.
# Name, unit, price in GNF, whether the price is a minimum.
DEMO_CATALOG = [
    ("Digitalisation d'entreprise", "forfait", 5_000_000, False),
    ("Site web vitrine", "forfait", 3_500_000, False),
    ("Djangain gestion scolaire", "licence annuelle par école", 4_000_000, False),
    ("Fangnie agents IA pour PME", "abonnement mensuel", 350_000, False),
    ("Boutique en ligne", "forfait", 7_000_000, False),
    ("Application mobile sur mesure", "forfait", 12_000_000, True),
    ("Maintenance et hébergement", "mensuel", 250_000, False),
    ("Formation numérique", "journée", 800_000, False),
    ("Identité visuelle", "forfait", 1_500_000, False),
]


async def _add_catalog(db: AsyncSession, tenant_id: UUID) -> None:
    """Also completes a demo tenant created before the catalog; nothing is overwritten."""
    await db.execute(
        update(Tenant)
        .where(Tenant.id == tenant_id, Tenant.quote_settings == {})
        .values(quote_settings=QUOTE_SETTINGS)
    )
    if await db.scalar(select(Product.id).limit(1)):
        return
    db.add_all(
        Product(
            tenant_id=tenant_id,
            name=name,
            unit=unit,
            unit_price_gnf=price,
            price_is_minimum=minimum,
        )
        for name, unit, price, minimum in DEMO_CATALOG
    )


async def _add_member(db: AsyncSession, tenant_id: UUID, name: str, phone: str, role: str) -> None:
    user = await db.scalar(select(AppUser).where(AppUser.phone == phone))
    if user is None:
        user = AppUser(name=name, phone=phone, is_superadmin=role == "owner")
        db.add(user)
        await db.flush()
    db.add(Membership(tenant_id=tenant_id, user_id=user.id, role=role))


async def _create_tenant(db: AsyncSession, tenant_id: UUID, settings: Settings) -> None:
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


async def seed() -> bool:
    """One transaction, so that a failed run leaves nothing half created."""
    settings = get_settings()
    if settings.app_env == "prod":
        raise RuntimeError("demo data must not be created in production")
    async with global_session() as db:
        existing = await db.scalar(select(Tenant.id).where(Tenant.slug == TENANT_SLUG))
    tenant_id = existing or uuid4()
    async with tenant_session(tenant_id) as db:
        if existing is None:
            await _create_tenant(db, tenant_id, settings)
        await _add_catalog(db, tenant_id)
    return existing is None


def main() -> None:
    created = asyncio.run(seed())
    print("Demo data created." if created else "Demo data already present.")


if __name__ == "__main__":
    main()
