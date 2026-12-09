"""Passwordless login: only users who belong to an active tenant can get a code."""

import hmac
import logging
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import security
from app.core.errors import InvalidCode
from app.db import global_session
from app.models import AppUser, LoginCode, Membership, Tenant

CODE_TTL = timedelta(minutes=5)
MAX_ATTEMPTS = 5

access_log = logging.getLogger("app.access")


@dataclass(frozen=True)
class Identity:
    user_id: UUID
    user_name: str
    phone: str
    is_superadmin: bool
    tenant_id: UUID
    tenant_name: str
    role: str


async def _find_identity(
    db: AsyncSession, *, phone: str | None = None, ids: tuple[UUID, UUID] | None = None
) -> Identity | None:
    query = (
        select(
            AppUser.id,
            AppUser.name,
            AppUser.phone,
            AppUser.is_superadmin,
            Tenant.id,
            Tenant.name,
            Membership.role,
        )
        .join(Membership, Membership.user_id == AppUser.id)
        .join(Tenant, Tenant.id == Membership.tenant_id)
        .where(Tenant.status == "active")
        .order_by(Membership.created_at, Membership.id)
        .limit(1)
    )
    if ids:
        query = query.where(AppUser.id == ids[0], Membership.tenant_id == ids[1])
    else:
        query = query.where(AppUser.phone == phone)
    row = (await db.execute(query)).first()
    return Identity(*row) if row else None


async def load_identity(user_id: UUID, tenant_id: UUID) -> Identity | None:
    async with global_session() as db:
        return await _find_identity(db, ids=(user_id, tenant_id))


async def issue_code(phone: str) -> str | None:
    """Return the code to send, or None for a number that cannot log in."""
    await security.enforce_code_rate_limit(phone)
    async with global_session() as db:
        identity = await _find_identity(db, phone=phone)
        if identity is None:
            access_log.warning("login code refused for unknown number ending %s", phone[-2:])
            return None
        code = security.generate_code()
        await db.execute(delete(LoginCode).where(LoginCode.user_id == identity.user_id))
        db.add(
            LoginCode(
                user_id=identity.user_id,
                code_hash=security.hash_code(code),
                expires_at=datetime.now(UTC) + CODE_TTL,
            )
        )
    return code


async def _consume_code(db: AsyncSession, user_id: UUID, code: str) -> bool:
    usable = (
        LoginCode.user_id == user_id,
        LoginCode.used_at.is_(None),
        LoginCode.expires_at > func.now(),
        LoginCode.attempts < MAX_ATTEMPTS,
    )
    attempt = await db.execute(
        update(LoginCode)
        .where(*usable)
        .values(attempts=LoginCode.attempts + 1)
        .returning(LoginCode.id, LoginCode.code_hash)
    )
    row = attempt.first()
    if row is None or not hmac.compare_digest(row.code_hash, security.hash_code(code)):
        return False
    await db.execute(update(LoginCode).where(LoginCode.id == row.id).values(used_at=func.now()))
    return True


async def verify_code(phone: str, code: str) -> Identity:
    async with global_session() as db:
        identity = await _find_identity(db, phone=phone)
        valid = identity is not None and await _consume_code(db, identity.user_id, code)
    # Raised outside the transaction so that the failed attempt stays counted.
    if identity is None or not valid:
        access_log.warning("login failed for number ending %s", phone[-2:])
        raise InvalidCode
    access_log.info("login succeeded for user %s", identity.user_id)
    return identity
